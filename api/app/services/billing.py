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

import httpx
from sqlalchemy import select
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
    auth = (settings.razorpay_key_id, settings.razorpay_key_secret.get_secret_value())
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            res = await client.post(f"{API}/subscriptions", json=body, auth=auth)
    except httpx.HTTPError as exc:
        raise ApiError("unavailable", "Razorpay didn't answer — try again in a minute") from exc
    if res.status_code >= 400:
        log.warning("Razorpay refused a subscription: %s %s", res.status_code, res.text[:300])
        raise ApiError("unavailable", "Razorpay couldn't start the checkout — try again later")
    return res.json()


async def subscribe(db: AsyncSession, user: User, settings: Settings) -> tuple[str, str]:
    """→ (subscription id, Razorpay's hosted checkout URL)."""
    if not enabled(settings):
        raise ApiError("unavailable", "Pro isn't on sale yet")
    if user.demo and not test_mode(settings):
        raise ApiError("forbidden", "The demo can't buy Pro. Sign up to upgrade")
    if user.plan == "pro":
        raise ApiError("conflict", "You're already on Pro")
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
    sub = (
        await db.execute(select(Subscription).where(Subscription.user_id == user.id))
    ).scalar_one_or_none()
    if sub is None:
        sub = Subscription(user_id=user.id, razorpay_subscription_id="", status="")
        db.add(sub)
    # A new checkout replaces an unfinished one; the old id's events then match nothing.
    sub.razorpay_subscription_id = created["id"]
    sub.status = created.get("status", "created")
    sub.current_end, sub.event_at = None, None
    await db.commit()
    return sub.razorpay_subscription_id, str(created.get("short_url", ""))


def valid_signature(body: bytes, signature: str, settings: Settings) -> bool:
    secret = settings.razorpay_webhook_secret
    if secret is None:
        return False
    expected = hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _at(value: object) -> dt.datetime | None:
    return dt.datetime.fromtimestamp(value, dt.UTC) if isinstance(value, int | float) else None


async def handle_event(db: AsyncSession, event_id: str, body: bytes) -> None:
    """Apply one verified webhook delivery, at most once per event id."""
    try:
        event = json.loads(body)
        name = str(event["event"])
        entity = event["payload"]["subscription"]["entity"]
        sub_id = str(entity["id"])
    except (ValueError, KeyError, TypeError):
        name, entity, sub_id, event = "", {}, "", {}
    first = (
        await db.execute(
            insert(WebhookEvent)
            .values(id=event_id)
            .on_conflict_do_nothing()
            .returning(WebhookEvent.id)
        )
    ).scalar_one_or_none()
    if first is None or name not in PRO_EVENTS | FREE_EVENTS:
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
    at = _at(event.get("created_at"))
    if row is None or (row[0].event_at and at and at < row[0].event_at):
        await db.commit()
        return
    sub, user = row
    sub.status = str(entity.get("status", sub.status))
    sub.current_end = _at(entity.get("current_end")) or sub.current_end
    sub.event_at = at or sub.event_at
    user.plan = "pro" if name in PRO_EVENTS else "free"
    await db.commit()


def event_id(request_id: str | None, body: bytes) -> str:
    """Razorpay's `x-razorpay-event-id`; the body's hash if a delivery ever lacks it."""
    return request_id or f"sha256:{hashlib.sha256(body).hexdigest()}"
