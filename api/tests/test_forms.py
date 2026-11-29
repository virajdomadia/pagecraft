"""A2: the published contact form → the site's inbox (always) and the owner's email (only when
email is on). A3: page views, one per visitor per day."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import limits
from tests.test_invites import sign_up

pytestmark = pytest.mark.db

SEO = {"title": "Chai Point", "description": "", "og_image": ""}
MESSAGE = {
    "name": "Kavya Rao",
    "email": "kavya@example.in",
    "message": "Do you take orders for 40 filter coffees on Saturday?",
    "website": "",
}


async def published_cafe(client: AsyncClient, outbox: list | None = None) -> tuple[str, str]:
    """A signed-up owner's café site, published (its contact section has the form on)."""
    await sign_up(client, "asha@example.in", outbox=outbox)
    site = (await client.post("/sites", json={"name": "Chai Point", "template": "cafe"})).json()
    res = await client.post(f"/sites/{site['id']}/publish", json={"slug": site["slug"], "seo": SEO})
    assert res.status_code == 200, res.text
    return site["id"], site["slug"]


async def card(client: AsyncClient, site_id: str) -> dict:
    return next(s for s in (await client.get("/sites")).json()["sites"] if s["id"] == site_id)


async def test_a_message_lands_in_the_inbox_and_counts_as_unread(
    db_client: AsyncClient, seeded: AsyncSession
) -> None:
    sid, slug = await published_cafe(db_client)
    res = await db_client.post(f"/public/sites/{slug}/submissions", json=MESSAGE)
    assert res.status_code == 204, res.text

    inbox = (await db_client.get(f"/sites/{sid}/submissions")).json()
    assert [(m["name"], m["email"], m["message"], m["read"]) for m in inbox] == [
        ("Kavya Rao", "kavya@example.in", MESSAGE["message"], False)
    ]
    assert (await card(db_client, sid))["unread"] == 1
    shown = inbox[0]["created_at"]
    res = await db_client.post(f"/sites/{sid}/submissions/read", json={"up_to": shown})
    assert res.status_code == 204
    assert (await card(db_client, sid))["unread"] == 0

    # Nobody else sees it.
    await sign_up(db_client, "meena@example.in", "Meena")
    assert (await db_client.get(f"/sites/{sid}/submissions")).status_code == 404


async def test_the_honeypot_is_thanked_and_dropped(
    db_client: AsyncClient, seeded: AsyncSession
) -> None:
    sid, slug = await published_cafe(db_client)
    bot = {**MESSAGE, "website": "https://cheap-seo.example"}
    assert (await db_client.post(f"/public/sites/{slug}/submissions", json=bot)).status_code == 204
    assert (await db_client.get(f"/sites/{sid}/submissions")).json() == []


async def test_five_a_minute_per_visitor(db_client: AsyncClient, seeded: AsyncSession) -> None:
    _, slug = await published_cafe(db_client)
    for _ in range(5):
        res = await db_client.post(f"/public/sites/{slug}/submissions", json=MESSAGE)
        assert res.status_code == 204
    res = await db_client.post(f"/public/sites/{slug}/submissions", json=MESSAGE)
    assert res.status_code == 429
    assert limits.MINUTE.total_seconds() == 60


async def test_only_published_sites_with_the_form_take_messages(
    db_client: AsyncClient, seeded: AsyncSession
) -> None:
    await sign_up(db_client, "asha@example.in")
    draft = (await db_client.post("/sites", json={"name": "Draft", "template": "cafe"})).json()
    res = await db_client.post(f"/public/sites/{draft['slug']}/submissions", json=MESSAGE)
    assert res.status_code == 404
    # The gym template's page has no contact form.
    gym = (await db_client.post("/sites", json={"name": "Iron", "template": "gym"})).json()
    await db_client.post(f"/sites/{gym['id']}/publish", json={"slug": gym["slug"], "seo": SEO})
    res = await db_client.post(f"/public/sites/{gym['slug']}/submissions", json=MESSAGE)
    assert res.status_code == 404
    for bad in ({**MESSAGE, "email": "not an email"}, {**MESSAGE, "message": "   "}):
        res = await db_client.post(f"/public/sites/{draft['slug']}/submissions", json=bad)
        assert res.status_code == 422


async def test_the_owner_is_emailed_only_when_email_is_on(
    db_client: AsyncClient, seeded: AsyncSession, outbox: list
) -> None:
    _, slug = await published_cafe(db_client, outbox)
    await db_client.post(f"/public/sites/{slug}/submissions", json=MESSAGE)
    assert [m["to"] for m in outbox] == ["asha@example.in"]
    assert "Kavya Rao" in outbox[0]["body"] and MESSAGE["message"] in outbox[0]["body"]
    assert "\n" not in outbox[0]["subject"]


async def test_demo_owners_are_never_emailed(
    db_client: AsyncClient, seeded: AsyncSession, outbox: list
) -> None:
    await db_client.post("/auth/demo", json={"as": "creator"})
    site = (await db_client.get("/sites")).json()["sites"][0]
    # The sandbox comes with a few messages already, so the inbox isn't empty on first look.
    assert site["unread"] >= 1
    await db_client.post(f"/sites/{site['id']}/publish", json={"slug": site["slug"], "seo": SEO})
    res = await db_client.post(f"/public/sites/{site['slug']}/submissions", json=MESSAGE)
    assert res.status_code == 204
    assert outbox == []


# --- A3: views ----------------------------------------------------------------------------------


async def test_reloads_by_one_visitor_count_once_per_day(
    db_client: AsyncClient, seeded: AsyncSession
) -> None:
    sid, slug = await published_cafe(db_client)
    phone = {"user-agent": "Mozilla/5.0 (Linux; Android 14)"}
    laptop = {"user-agent": "Mozilla/5.0 (Windows NT 10.0)"}
    for _ in range(3):
        res = await db_client.post(f"/public/sites/{slug}/views", headers=phone)
        assert res.status_code == 204
    await db_client.post(f"/public/sites/{slug}/views", headers=laptop)

    views = (await card(db_client, sid))["views"]
    assert len(views) == 30 and views[-1] == 2 and sum(views) == 2


async def test_views_only_for_published_sites(db_client: AsyncClient, seeded: AsyncSession) -> None:
    await sign_up(db_client, "asha@example.in")
    draft = (await db_client.post("/sites", json={"name": "Draft", "template": "cafe"})).json()
    assert (await db_client.post(f"/public/sites/{draft['slug']}/views")).status_code == 404


async def test_the_demo_sandbox_comes_with_a_view_history(
    db_client: AsyncClient, seeded: AsyncSession
) -> None:
    await db_client.post("/auth/demo", json={"as": "creator"})
    site = (await db_client.get("/sites")).json()["sites"][0]
    assert sum(site["views"]) > 0
