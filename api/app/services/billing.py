"""The Pro plan (A1) on Razorpay subscriptions.

Checkout is Razorpay's own hosted page (the subscription's `short_url`), so no payment script
or frame ever runs on Pagecraft's origin. The plan only changes when Razorpay's webhook says
so: `X-Razorpay-Signature` is an HMAC-SHA256 of the raw body with the webhook secret, every
event id is recorded once (a replay does nothing), and an event older than the last one applied
to that subscription is ignored (Razorpay doesn't promise order).
"""

import datetime as dt
import hashlib
import hmac
import json
import logging
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import ApiError
from app.models import Subscription, User, WebhookEvent

log = logging.getLogger(__name__)

API = "https://api.razorpay.com/v1"
PRICE = "₹299 / month"
CYCLES = 12  # a year of monthly charges, then Razorpay completes the subscription
PRO_EVENTS = {"subscription.activated", "subscription.charged", "subscription.resumed"}
AUTHENTICATED = "subscription.authenticated"  # paid, first charge pending: status only
REUSE_FOR = dt.timedelta(minutes=30)
ENDED = ("cancelled", "completed")  # final in Razorpay: never active again
FREE_EVENTS = {
    "subscription.cancelled",
    "subscription.halted",
    "subscription.completed",
    "subscription.paused",
}


def enabled(settings: Settings) -> bool:
    return bool(
        settings.razorpay_key_id
        and settings.razorpay_key_secret
        and settings.razorpay_webhook_secret
        and settings.razorpay_plan_id
    )


def test_mode(settings: Settings) -> bool:
    return (settings.razorpay_key_id or "").startswith("rzp_test_")


async def create_subscription(settings: Settings, body: dict[str, Any]) -> dict[str, Any]:
    assert settings.razorpay_key_id and settings.razorpay_key_secret
    import httpx  # here, not at module load: see app/services/revalidate.py

    auth = (settings.razorpay_key_id, settings.razorpay_key_secret.get_secret_value())
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            res = await client.post(f"{API}/subscriptions", json=body, auth=auth)
    except httpx.HTTPError as exc:
        raise ApiError("unavailable", "Razorpay didn't answer. Try again in a minute") from exc
    if res.status_code >= 400:
        log.warning("Razorpay refused a subscription: %s %s", res.status_code, res.text[:300])
        raise ApiError("unavailable", "Razorpay couldn't start the checkout. Try again later")
    return res.json()


async def subscribe(db: AsyncSession, user: User, settings: Settings) -> tuple[str, str]:
    """→ (subscription id, Razorpay's hosted checkout URL). An unpaid checkout, however old,
    is handed back instead of a second subscription, so a double click, a second tab or a
    return days later can't leave two payable subscriptions. A paid one from the last half
    hour waits for its webhook."""
    if not enabled(settings):
        raise ApiError("unavailable", "Pro isn't on sale yet")
    if user.demo and not test_mode(settings):
        raise ApiError("forbidden", "The demo can't buy Pro. Sign up to upgrade")
    if user.plan == "pro":
        raise ApiError("conflict", "You're already on Pro")
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())
    recent = (
        await db.execute(
            select(Subscription)
            .where(
                Subscription.user_id == user.id,
                or_(
                    Subscription.status == "created",
                    (Subscription.created_at > func.now() - REUSE_FOR)
                    & Subscription.status.in_(("authenticated", "active")),
                ),
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if recent is not None and recent.status != "created":
        raise ApiError("conflict", "Your payment went through. Pro switches on within a minute")
    if recent is not None:
        await db.commit()
        return recent.razorpay_subscription_id, recent.short_url
    created = await create_subscription(
        settings,
        {
            "plan_id": settings.razorpay_plan_id,
            "total_count": CYCLES,
            "quantity": 1,
            "customer_notify": 1,
            "notes": {"user_id": str(user.id)},
        },
    )
    url = str(created.get("short_url") or "")
    if not url.startswith("https://"):
        raise ApiError("unavailable", "Razorpay couldn't start the checkout. Try again later")
    # One row per Razorpay subscription, never overwritten: a late event always finds its row.
    db.add(
        Subscription(
            user_id=user.id,
            razorpay_subscription_id=str(created["id"]),
            status=str(created.get("status", "created")),
            short_url=url,
        )
    )
    await db.commit()
    return str(created["id"]), url


def valid_signature(body: bytes, signature: str, settings: Settings) -> bool:
    secret = settings.razorpay_webhook_secret
    if secret is None:
        return False
    expected = hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.encode("utf-8", "ignore"))


def _at(value: object) -> dt.datetime | None:
    return dt.datetime.fromtimestamp(value, dt.UTC) if isinstance(value, int | float) else None


async def handle_event(db: AsyncSession, body: bytes) -> None:
    """Apply one verified webhook delivery at most once. The dedupe key is the hash of the
    signed body (Razorpay's retries resend it byte for byte), not the unsigned event-id
    header, so a captured body can't be replayed under a new id."""
    try:
        event = json.loads(body)
        name = str(event["event"])
        entity = event["payload"]["subscription"]["entity"]
        sub_id = str(entity["id"])
        at = _at(event["created_at"])
    except (ValueError, KeyError, TypeError):
        name, entity, sub_id, at = "", {}, "", None
    first = (
        await db.execute(
            insert(WebhookEvent)
            .values(id=f"sha256:{hashlib.sha256(body).hexdigest()}")
            .on_conflict_do_nothing()
            .returning(WebhookEvent.id)
        )
    ).scalar_one_or_none()
    if first is None or at is None or name not in PRO_EVENTS | FREE_EVENTS | {AUTHENTICATED}:
        await db.commit()
        return
    row = (
        await db.execute(
            select(Subscription, User)
            .join(User, User.id == Subscription.user_id)
            .where(Subscription.razorpay_subscription_id == sub_id)
            .with_for_update()
        )
    ).first()
    if row is None or (row[0].event_at and at < row[0].event_at):
        await db.commit()  # not ours (another app on the account), or older than what we know
        return
    if name in PRO_EVENTS and row[0].status in ENDED:
        await db.commit()  # a same-second event arriving late can't revive an ended one
        return
    sub, user = row
    sub.status = str(entity.get("status", sub.status))
    sub.current_end = _at(entity.get("current_end")) or sub.current_end
    sub.event_at = at
    if name in PRO_EVENTS:
        user.plan = "pro"
    elif name in FREE_EVENTS:
        # An old subscription ending doesn't end a newer one that's still running.
        others = await db.execute(
            select(Subscription.id).where(
                Subscription.user_id == user.id,
                Subscription.id != sub.id,
                Subscription.status == "active",
            )
        )
        if others.first() is None:
            user.plan = "free"
    await db.commit()
