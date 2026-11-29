"""L5: version history: an autosave per 30 minutes of editing, one per publish, one before a
restore, the newest 10 kept, members only."""

import datetime as dt
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SiteSnapshot
from app.services import crdt, history
from app.services.history import KEEP
from tests.test_api import SEO, load_doc, new_site, push, set_headline, sign_up

pytestmark = pytest.mark.db


async def labels(client: AsyncClient, sid: str) -> list[str]:
    res = await client.get(f"/sites/{sid}/snapshots")
    assert res.status_code == 200, res.text
    return [s["label"] for s in res.json()]


async def test_autosave_publish_and_restore_points(
    db_client: AsyncClient, db: AsyncSession, seeded: AsyncSession
) -> None:
    await sign_up(db_client)
    sid = (await new_site(db_client))["id"]
    doc = await load_doc(db_client, sid)
    await push(db_client, sid, doc, set_headline("First"))
    await push(db_client, sid, doc, set_headline("Second"))
    assert await labels(db_client, sid) == ["Autosave"]  # not one per keystroke

    await db.execute(
        update(SiteSnapshot).values(created_at=SiteSnapshot.created_at - dt.timedelta(minutes=31))
    )
    await db.commit()
    await push(db_client, sid, doc, set_headline("Third"))
    assert await labels(db_client, sid) == ["Autosave", "Autosave"]

    pub = await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
    assert pub.status_code == 200
    snaps = (await db_client.get(f"/sites/{sid}/snapshots")).json()
    assert snaps[0]["label"] == "Published v1" and snaps[0]["author"] == "Asha"
    content = (await db_client.get(f"/sites/{sid}/snapshots/{snaps[0]['id']}")).json()["content"]
    assert content == crdt.export(await load_doc(db_client, sid))
    assert content["sections"][1]["props"]["headline"] == "Third"

    assert (await db_client.post(f"/sites/{sid}/snapshots")).status_code == 204
    assert (await labels(db_client, sid))[0] == "Before restore"


async def test_ten_are_kept_and_published_versions_outlast_autosaves(
    db_client: AsyncClient, db: AsyncSession, seeded: AsyncSession
) -> None:
    await sign_up(db_client)
    sid = (await new_site(db_client))["id"]
    pub = await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
    assert pub.status_code == 200
    for i in range(KEEP + 2):
        await history.take(db, uuid.UUID(sid), {"site": {}, "sections": []}, f"Autosave {i}", None)
        await db.commit()
    got = await labels(db_client, sid)
    assert len(got) == KEEP
    assert "Published v1" in got and f"Autosave {KEEP + 1}" in got and "Autosave 0" not in got
    # The endpoint is limited, so nobody can flush the history with "Before restore".
    codes = [(await db_client.post(f"/sites/{sid}/snapshots")).status_code for _ in range(11)]
    assert codes[-1] == 429


async def test_history_is_members_only(db_client: AsyncClient, seeded: AsyncSession) -> None:
    await sign_up(db_client)
    sid = (await new_site(db_client))["id"]
    await db_client.post(f"/sites/{sid}/snapshots")
    snap = (await db_client.get(f"/sites/{sid}/snapshots")).json()[0]["id"]
    other = (await new_site(db_client, "Dosa Ghar"))["id"]
    assert (await db_client.get(f"/sites/{other}/snapshots/{snap}")).status_code == 404

    db_client.cookies.clear()
    await sign_up(db_client, "ravi@example.com")
    for path in (f"/sites/{sid}/snapshots", f"/sites/{sid}/snapshots/{snap}"):
        assert (await db_client.get(path)).status_code == 404
    assert (await db_client.post(f"/sites/{sid}/snapshots")).status_code == 404
