"""A1: the Pro plan through Razorpay subscriptions (test mode). Razorpay itself is mocked: the
test account has Subscriptions switched off, and CI has no keys anyway."""

import hashlib
import hmac
import json
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import billing
from tests.test_invites import sign_up

pytestmark = pytest.mark.db

SECRET = "whsec_test"
SEO = {"title": "Chai Point", "description": "", "og_image": ""}


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    return {
        "razorpay_key_id": "rzp_test_abc",
        "razorpay_key_secret": "secret",
        "razorpay_webhook_secret": SECRET,
        "razorpay_plan_id": "plan_pro",
    }


@pytest.fixture
def razorpay(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Every subscription create the API sends, answered like Razorpay does."""
    calls: list[dict[str, Any]] = []

    async def create(_settings: Any, body: dict[str, Any]) -> dict[str, Any]:
        calls.append(body)
        n = len(calls)
        return {"id": f"sub_{n}", "short_url": f"https://rzp.io/rzp/{n}", "status": "created"}

    monkeypatch.setattr(billing, "create_subscription", create)
    return calls


def event(name: str, sub_id: str, at: int, status: str) -> bytes:
    body = {
        "entity": "event",
        "event": name,
        "created_at": at,
        "payload": {
            "subscription": {
                "entity": {"id": sub_id, "status": status, "current_end": at + 30 * 86400}
            }
        },
    }
    return json.dumps(body).encode()


async def hook(client: AsyncClient, body: bytes, event_id: str, secret: str = SECRET) -> int:
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    res = await client.post(
        "/webhooks/razorpay",
        content=body,
        headers={
            "content-type": "application/json",
            "x-razorpay-signature": sig,
            "x-razorpay-event-id": event_id,
        },
    )
    return res.status_code


async def plan(client: AsyncClient) -> str:
    return (await client.get("/auth/me")).json()["plan"]


async def subscribe(client: AsyncClient) -> str:
    res = await client.post("/billing/subscribe")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["short_url"].startswith("https://rzp.io/")
    return body["subscription_id"]


async def test_subscribe_then_activated_flips_the_plan_and_unlocks_pro(
    db_client: AsyncClient, seeded: AsyncSession, razorpay: list
) -> None:
    await sign_up(db_client, "asha@example.in")
    sid = await subscribe(db_client)
    assert razorpay[0]["plan_id"] == "plan_pro"
    assert await plan(db_client) == "free"  # nothing changes until Razorpay says so

    assert await hook(db_client, event("subscription.activated", sid, 1_000, "active"), "e1") == 200
    assert await plan(db_client) == "pro"
    billing_state = (await db_client.get("/billing")).json()
    assert billing_state["plan"] == "pro" and billing_state["status"] == "active"
    assert (await db_client.get("/sites")).json()["limit"] == 20

    templates = (await db_client.get("/templates")).json()
    premium = [t for t in templates if t["premium"]]
    assert len(premium) == 3 and not any(t["locked"] for t in premium)
    res = await db_client.post("/sites", json={"name": "Lens", "template": premium[0]["key"]})
    assert res.status_code == 201, res.text

    # The next publish has no badge (web renders it only for plan "free").
    site = res.json()
    res = await db_client.post(
        f"/sites/{site['id']}/publish", json={"slug": site["slug"], "seo": SEO}
    )
    assert res.status_code == 200, res.text
    public = (await db_client.get(f"/public/sites/{site['slug']}")).json()
    assert public["plan"] == "pro"


async def test_subscription_webhook_replay(
    db_client: AsyncClient, seeded: AsyncSession, razorpay: list
) -> None:
    await sign_up(db_client, "asha@example.in")
    sid = await subscribe(db_client)
    activated = event("subscription.activated", sid, 1_000, "active")
    assert await hook(db_client, activated, "e1") == 200
    assert (
        await hook(db_client, event("subscription.cancelled", sid, 2_000, "cancelled"), "e2") == 200
    )
    assert await plan(db_client) == "free"

    # Replaying an event does nothing (even under a new, unsigned event-id header), and neither
    # does an older one that arrives late.
    assert await hook(db_client, activated, "e1") == 200
    assert await hook(db_client, activated, "e-forged") == 200
    assert await plan(db_client) == "free"
    assert await hook(db_client, event("subscription.charged", sid, 1_500, "active"), "e3") == 200
    assert await plan(db_client) == "free"


async def test_webhook_refuses_a_bad_signature(
    db_client: AsyncClient, seeded: AsyncSession, razorpay: list
) -> None:
    await sign_up(db_client, "asha@example.in")
    sid = await subscribe(db_client)
    body = event("subscription.activated", sid, 1_000, "active")
    assert await hook(db_client, body, "e1", secret="wrong") == 401
    assert await plan(db_client) == "free"
    # The refused delivery wasn't recorded: the genuine one still applies.
    assert await hook(db_client, body, "e1") == 200
    assert await plan(db_client) == "pro"


async def test_already_pro_cant_subscribe_twice(
    db_client: AsyncClient, seeded: AsyncSession, razorpay: list
) -> None:
    await sign_up(db_client, "asha@example.in")
    assert (await db_client.get("/auth/me")).json()["billing"] is True
    assert (await db_client.get("/health")).json()["billing"] is True
    sid = await subscribe(db_client)
    await hook(db_client, event("subscription.activated", sid, 1_000, "active"), "e1")
    assert (await db_client.post("/billing/subscribe")).status_code == 409
    assert len(razorpay) == 1


async def test_a_second_click_reuses_the_checkout_and_a_paid_one_waits(
    db_client: AsyncClient, seeded: AsyncSession, razorpay: list
) -> None:
    await sign_up(db_client, "asha@example.in")
    first = await subscribe(db_client)
    assert await subscribe(db_client) == first and len(razorpay) == 1
    # Paid (authenticated) but not charged yet: no second subscription, and its later
    # activation still finds the row.
    await hook(db_client, event("subscription.authenticated", first, 1_000, "authenticated"), "a")
    assert (await db_client.post("/billing/subscribe")).status_code == 409
    await hook(db_client, event("subscription.activated", first, 1_100, "active"), "b")
    assert await plan(db_client) == "pro" and len(razorpay) == 1


async def test_demo_sandbox_can_subscribe_in_test_mode(
    db_client: AsyncClient, seeded: AsyncSession, razorpay: list
) -> None:
    await db_client.post("/auth/demo", json={"as": "creator"})
    assert (await db_client.post("/billing/subscribe")).status_code == 200  # rzp_test_ key


LIVE = {
    "razorpay_key_id": "rzp_live_abc",
    "razorpay_key_secret": "secret",
    "razorpay_webhook_secret": SECRET,
    "razorpay_plan_id": "plan_pro",
}


@pytest.mark.parametrize("settings_overrides", [LIVE])
async def test_demo_sandbox_never_starts_a_live_subscription(
    db_client: AsyncClient, seeded: AsyncSession, razorpay: list
) -> None:
    await db_client.post("/auth/demo", json={"as": "creator"})
    assert (await db_client.post("/billing/subscribe")).status_code == 403
    assert razorpay == []


@pytest.mark.parametrize("settings_overrides", [{}])
async def test_billing_off_says_so(db_client: AsyncClient, seeded: AsyncSession) -> None:
    await sign_up(db_client, "asha@example.in")
    assert (await db_client.get("/billing")).json()["enabled"] is False
    assert (await db_client.post("/billing/subscribe")).status_code == 503
    # The same flag hides "Upgrade" in the studio and on the landing page.
    assert (await db_client.get("/auth/me")).json()["billing"] is False
    assert (await db_client.get("/health")).json()["billing"] is False


async def test_an_old_unpaid_checkout_is_reused_not_doubled(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession, razorpay: list
) -> None:
    """M3 (rv3 probe): a checkout left open for hours is still the one handed back."""
    from sqlalchemy import text, update

    from app.models import Subscription

    await sign_up(db_client, "asha@example.in")
    first = await subscribe(db_client)
    await db.execute(update(Subscription).values(created_at=text("now() - interval '3 days'")))
    await db.commit()
    assert await subscribe(db_client) == first and len(razorpay) == 1


async def test_a_same_second_cancel_beats_a_late_activation(
    db_client: AsyncClient, seeded: AsyncSession, razorpay: list
) -> None:
    """L1: events in the same second, arriving reversed, don't leave a cancelled user on Pro."""
    await sign_up(db_client, "asha@example.in")
    sid = await subscribe(db_client)
    await hook(db_client, event("subscription.activated", sid, 1_000, "active"), "a")
    await hook(db_client, event("subscription.cancelled", sid, 2_000, "cancelled"), "c")
    await hook(db_client, event("subscription.charged", sid, 2_000, "active"), "d")
    assert await plan(db_client) == "free"
