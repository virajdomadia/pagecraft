"""L6: publish diff, the draft against the last publication, per section."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Site
from app.services.publish import section_diff
from tests.test_api import SEO, load_doc, new_site, push, set_headline, sign_up

pytestmark = pytest.mark.db


async def diff(client: AsyncClient, sid: str) -> dict:
    res = await client.get(f"/sites/{sid}/publish/diff")
    assert res.status_code == 200, res.text
    return res.json()


async def test_one_headline_lists_exactly_that_section(
    db_client: AsyncClient, seeded: AsyncSession
) -> None:
    await sign_up(db_client)
    sid = (await new_site(db_client))["id"]
    assert await diff(db_client, sid) == {"version": None, "changed": [], "site_changed": False}

    await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
    assert await diff(db_client, sid) == {"version": 1, "changed": [], "site_changed": False}

    doc = await load_doc(db_client, sid)
    await push(db_client, sid, doc, set_headline("Filter kaapi, all day"))
    got = await diff(db_client, sid)
    assert got["changed"] == [{"section_id": "s_hero01", "type": "hero", "change": "edited"}]
    assert got["site_changed"] is False


async def test_added_removed_and_site_changes(db_client: AsyncClient, seeded: AsyncSession) -> None:
    await sign_up(db_client)
    sid = (await new_site(db_client))["id"]
    await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
    doc = await load_doc(db_client, sid)

    def edit(site, sections) -> None:  # type: ignore[no-untyped-def]
        sections.pop(3)  # the gallery
        site["theme"]["palette"] = "sage"
        site["seo"]["title"] = "Not a change: SEO is set in the dialog itself"

    await push(db_client, sid, doc, edit)
    got = await diff(db_client, sid)
    assert got["changed"] == [{"section_id": "s_room01", "type": "gallery", "change": "removed"}]
    assert got["site_changed"] is True

    # Publishing the draft brings it back to "nothing changed".
    await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
    assert await diff(db_client, sid) == {"version": 2, "changed": [], "site_changed": False}


async def test_diff_is_members_only(
    db_client: AsyncClient, db: AsyncSession, seeded: AsyncSession
) -> None:
    await sign_up(db_client)
    sid = (await new_site(db_client))["id"]
    db_client.cookies.clear()
    await sign_up(db_client, "ravi@example.com")
    assert (await db_client.get(f"/sites/{sid}/publish/diff")).status_code == 404

    # A demo sandbox can't read the public showcase either.
    db_client.cookies.clear()
    await db_client.post("/auth/demo", json={"as": "creator"})
    showcase = (await db.execute(select(Site).where(Site.slug == "kaapi-corner"))).scalar_one()
    assert (await db_client.get(f"/sites/{showcase.id}/publish/diff")).status_code == 404
    mine = (await db_client.get("/sites")).json()["sites"][0]["id"]
    assert (await diff(db_client, mine))["changed"] == []

    db_client.cookies.clear()
    assert (await db_client.get(f"/sites/{sid}/publish/diff")).status_code == 401


def test_section_diff_added_and_reordered() -> None:
    a = {"id": "a", "type": "hero", "variant": "split", "props": {"headline": "Hi"}}
    b = {"id": "b", "type": "contact", "variant": "card", "props": {}}
    c = {"id": "c", "type": "footer", "variant": "simple", "props": {}}
    site = {"name": "Chai Point", "theme": {"palette": "espresso"}}
    old = {"site": site, "sections": [a, b]}
    changed, site_changed = section_diff(old, {"site": site, "sections": [b, a, c]})
    assert changed == [{"section_id": "c", "type": "footer", "change": "added"}]
    assert site_changed is True  # the order changed
