"""Email verification (29 Nov decision): only while email is on. A new real account gets a
one-time link and must use it before it can publish or invite; drafts stay editable. With email
off nothing changes, demo sandboxes are exempt, and accounts from before are verified."""

import re

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.test_invites import sign_up

pytestmark = pytest.mark.db

SEO = {"title": "Chai Point", "description": "", "og_image": ""}


def verify_token(mail: dict[str, str]) -> str:
    return re.search(r"/verify#token=([\w-]+)", mail["body"]).group(1)  # type: ignore[union-attr]


async def make_site(client: AsyncClient) -> tuple[str, str]:
    res = await client.post("/sites", json={"name": "Chai Point", "template": "cafe"})
    assert res.status_code == 201, res.text
    return res.json()["id"], res.json()["slug"]


async def test_email_off_sign_up_is_verified_and_can_publish(
    db_client: AsyncClient, seeded: AsyncSession
) -> None:
    await sign_up(db_client, "asha@example.in")
    assert (await db_client.get("/auth/me")).json()["verified"] is True
    sid, slug = await make_site(db_client)
    res = await db_client.post(f"/sites/{sid}/publish", json={"slug": slug, "seo": SEO})
    assert res.status_code == 200, res.text


async def test_email_on_new_account_must_verify_before_publish_and_invite(
    db_client: AsyncClient, seeded: AsyncSession, outbox: list
) -> None:
    await sign_up(db_client, "asha@example.in")
    assert (await db_client.get("/auth/me")).json()["verified"] is False
    assert outbox[0]["to"] == "asha@example.in"

    # Drafts still work.
    sid, slug = await make_site(db_client)
    doc = await db_client.get(f"/sites/{sid}/doc")
    assert doc.status_code == 200

    publish = await db_client.post(f"/sites/{sid}/publish", json={"slug": slug, "seo": SEO})
    assert publish.status_code == 403 and publish.json()["error"]["code"] == "unverified"
    invite = await db_client.post(f"/sites/{sid}/invites", json={"email": "ravi@example.in"})
    assert invite.status_code == 403 and invite.json()["error"]["code"] == "unverified"

    token = verify_token(outbox[0])
    assert (await db_client.post("/auth/verify", json={"token": "x" * 20})).status_code == 404
    ok = await db_client.post("/auth/verify", json={"token": token})
    assert ok.status_code == 200 and ok.json()["verified"] is True
    assert (await db_client.post("/auth/verify", json={"token": token})).status_code == 404

    res = await db_client.post(f"/sites/{sid}/publish", json={"slug": slug, "seo": SEO})
    assert res.status_code == 200, res.text
    res = await db_client.post(f"/sites/{sid}/invites", json={"email": "ravi@example.in"})
    assert res.status_code == 201, res.text


async def test_resend_sends_a_fresh_link_and_is_capped(
    db_client: AsyncClient, seeded: AsyncSession, outbox: list
) -> None:
    await sign_up(db_client, "asha@example.in")
    for _ in range(3):
        assert (await db_client.post("/auth/verify/resend")).status_code == 204
    assert len(outbox) == 4
    assert (await db_client.post("/auth/verify/resend")).status_code == 429
    # The newest link works.
    res = await db_client.post("/auth/verify", json={"token": verify_token(outbox[-1])})
    assert res.status_code == 200


async def test_turning_email_off_later_never_locks_anyone_out(
    db_client: AsyncClient, seeded: AsyncSession, outbox: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_up(db_client, "asha@example.in")
    from app.services import email

    monkeypatch.setattr(email, "enabled", lambda _s: False)
    assert (await db_client.get("/auth/me")).json()["verified"] is True
    sid, slug = await make_site(db_client)
    res = await db_client.post(f"/sites/{sid}/publish", json={"slug": slug, "seo": SEO})
    assert res.status_code == 200, res.text


async def test_demo_sandboxes_are_exempt(
    db_client: AsyncClient, seeded: AsyncSession, outbox: list
) -> None:
    await db_client.post("/auth/demo", json={"as": "creator"})
    assert (await db_client.get("/auth/me")).json()["verified"] is True
    site = (await db_client.get("/sites")).json()["sites"][0]
    res = await db_client.post(
        f"/sites/{site['id']}/publish", json={"slug": site["slug"], "seo": SEO}
    )
    assert res.status_code == 200, res.text
    assert outbox == []


async def test_a_link_older_than_a_week_has_expired(
    db_client: AsyncClient, seeded: AsyncSession, outbox: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    """L3: the link's issue time is part of the hashed token, so it can't be extended."""
    import datetime as dt

    from app.services import invites

    await sign_up(db_client, "asha@example.in")
    later = invites._now() + invites.VERIFY_FOR + dt.timedelta(minutes=1)
    monkeypatch.setattr(invites, "_now", lambda: later)
    res = await db_client.post("/auth/verify", json={"token": verify_token(outbox[0])})
    assert res.status_code == 404 and "expired" in res.text
