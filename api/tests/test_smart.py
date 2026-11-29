"""Milestone 3.1. A4: AI copy suggestions (Claude is mocked; CI has no key) respect the field's
length limit, are capped per user / per demo / overall, and change nothing by themselves.
A5: comments, and a comment posted in one tab reaches the other over the stream. A6: duplicate."""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import copy_ai
from tests.live import collect, sse
from tests.test_invites import sign_up

pytestmark = pytest.mark.db


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    return {"anthropic_api_key": "sk-ant-test"}


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """What the API asks Claude, answered with one suggestion too long for a headline."""
    asked: list[dict[str, Any]] = []

    async def ask(_settings: Any, system: str, prompt: str) -> list[str]:
        asked.append({"system": system, "prompt": prompt})
        return [
            "Filter coffee, brewed every hour since 2019.",
            "x" * 200,
            "  Your morning kaapi, done right.  ",
            "Indiranagar's slowest, best coffee.",
        ]

    monkeypatch.setattr(copy_ai, "ask", ask)
    return asked


async def cafe(client: AsyncClient, address: str = "asha@example.in") -> str:
    await sign_up(client, address)
    res = await client.post("/sites", json={"name": "Chai Point", "template": "cafe"})
    return res.json()["id"]


REWRITE = {"section_id": "s_hero01", "path": ["headline"], "brief": "for a bakery in Indiranagar"}


async def test_suggestions_respect_the_limit_and_change_nothing(
    db_client: AsyncClient, seeded: AsyncSession, claude: list
) -> None:
    sid = await cafe(db_client)
    assert (await db_client.get(f"/sites/{sid}")).json()["ai_copy"] is True
    before = (await db_client.get(f"/sites/{sid}/doc")).json()["seq"]

    res = await db_client.post(f"/sites/{sid}/ai/rewrite", json=REWRITE)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["max"] == 90
    assert body["suggestions"] == [
        "Filter coffee, brewed every hour since 2019.",
        "Your morning kaapi, done right.",
        "Indiranagar's slowest, best coffee.",
    ]
    assert all(len(s) <= 90 for s in body["suggestions"])
    # The site's name, the current text, the brief and the limit all reach the prompt.
    prompt = claude[0]["prompt"]
    assert "Chai Point" in prompt and "bakery in Indiranagar" in prompt and "90" in prompt
    # Nothing was applied: the document is exactly as it was.
    assert (await db_client.get(f"/sites/{sid}/doc")).json()["seq"] == before


async def test_list_item_fields_use_their_own_limit(
    db_client: AsyncClient, seeded: AsyncSession, claude: list
) -> None:
    sid = await cafe(db_client)
    body = {"section_id": "s_menu01", "path": ["items", 0, "title"], "brief": ""}
    res = await db_client.post(f"/sites/{sid}/ai/rewrite", json=body)
    assert res.status_code == 200 and res.json()["max"] == 60


@pytest.mark.parametrize(
    "path", [["cta", "href"], ["image", "url"], ["anchor"], ["nope"], ["items", "x"]]
)
async def test_only_text_fields_can_be_rewritten(
    db_client: AsyncClient, seeded: AsyncSession, claude: list, path: list
) -> None:
    sid = await cafe(db_client)
    body = {**REWRITE, "path": path}
    assert (await db_client.post(f"/sites/{sid}/ai/rewrite", json=body)).status_code == 422
    assert claude == []


async def test_daily_caps_per_user_and_tighter_in_the_demo(
    db_client: AsyncClient, seeded: AsyncSession, claude: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    await db_client.post("/auth/demo", json={"as": "creator"})
    sid = (await db_client.get("/sites")).json()["sites"][0]["id"]
    for _ in range(copy_ai.DEMO_PER_DAY):
        assert (await db_client.post(f"/sites/{sid}/ai/rewrite", json=REWRITE)).status_code == 200
    assert (await db_client.post(f"/sites/{sid}/ai/rewrite", json=REWRITE)).status_code == 429

    # Real accounts share their own ceiling: the demo's calls didn't use it up.
    monkeypatch.setattr(copy_ai, "ALL_PER_DAY", 1)
    real = await cafe(db_client)
    assert (await db_client.post(f"/sites/{real}/ai/rewrite", json=REWRITE)).status_code == 200
    assert (await db_client.post(f"/sites/{real}/ai/rewrite", json=REWRITE)).status_code == 429


@pytest.mark.parametrize("settings_overrides", [{}])
async def test_without_a_key_the_button_is_off(
    db_client: AsyncClient, seeded: AsyncSession, claude: list
) -> None:
    sid = await cafe(db_client)
    assert (await db_client.get(f"/sites/{sid}")).json()["ai_copy"] is False
    assert (await db_client.post(f"/sites/{sid}/ai/rewrite", json=REWRITE)).status_code == 503
    assert claude == []


async def test_strangers_get_404(
    db_client: AsyncClient, seeded: AsyncSession, claude: list
) -> None:
    sid = await cafe(db_client)
    await sign_up(db_client, "meena@example.in", "Meena")
    assert (await db_client.post(f"/sites/{sid}/ai/rewrite", json=REWRITE)).status_code == 404


# --- A5: comments -------------------------------------------------------------------------------


async def test_comments_thread_and_resolve(db_client: AsyncClient, seeded: AsyncSession) -> None:
    sid = await cafe(db_client)
    res = await db_client.post(
        f"/sites/{sid}/comments", json={"section_id": "s_hero01", "body": "  Shorter headline?  "}
    )
    assert res.status_code == 201, res.text
    comment = res.json()
    assert comment["body"] == "Shorter headline?" and comment["author"]["name"] == "Asha"
    assert comment["resolved"] is False
    assert (
        await db_client.post(f"/sites/{sid}/comments/{comment['id']}/resolve")
    ).status_code == 204
    listed = (await db_client.get(f"/sites/{sid}/comments")).json()
    assert [(c["section_id"], c["resolved"]) for c in listed] == [("s_hero01", True)]
    blank = {"section_id": "s_hero01", "body": "   "}
    assert (await db_client.post(f"/sites/{sid}/comments", json=blank)).status_code == 422

    await sign_up(db_client, "meena@example.in", "Meena")
    assert (await db_client.get(f"/sites/{sid}/comments")).status_code == 404


async def test_a_comment_posted_in_one_tab_appears_in_the_other(site: dict) -> None:
    sid, asha, ravi = site["id"], site["asha"], site["ravi"]
    stream = sse(ravi, f"/sites/{sid}/stream")
    await collect(stream, lambda g: len(g) == 1)  # hello
    res = await asha.post(
        f"/sites/{sid}/comments", json={"section_id": "s_menu01", "body": "Add the jaggery note"}
    )
    assert res.status_code == 201
    got = await collect(stream, lambda g: any(name == "comments" for name, _ in g))
    assert any(name == "comments" for name, _ in got)
    listed = (await ravi.get(f"/sites/{sid}/comments")).json()
    assert [c["body"] for c in listed] == ["Add the jaggery note"]
    await stream.aclose()


async def test_the_demo_sandbox_comes_with_a_comment_thread(
    db_client: AsyncClient, seeded: AsyncSession
) -> None:
    await db_client.post("/auth/demo", json={"as": "creator"})
    sid = (await db_client.get("/sites")).json()["sites"][0]["id"]
    listed = (await db_client.get(f"/sites/{sid}/comments")).json()
    assert len({c["author"]["name"] for c in listed}) == 2


# --- A6: duplicate ------------------------------------------------------------------------------


async def test_duplicate_copies_the_current_page_within_the_plan(
    db_client: AsyncClient, seeded: AsyncSession
) -> None:
    sid = await cafe(db_client)
    res = await db_client.patch(f"/sites/{sid}", json={"name": "Chai Point Koramangala"})
    assert res.status_code == 200
    res = await db_client.post(f"/sites/{sid}/duplicate")
    assert res.status_code == 201, res.text
    copy = res.json()
    assert copy["name"] == "Chai Point Koramangala copy" and copy["role"] == "owner"
    assert copy["id"] != sid and copy["status"] == "draft"
    original = (await db_client.get(f"/sites/{sid}")).json()
    duplicate = (await db_client.get(f"/sites/{copy['id']}")).json()
    assert [s["type"] for s in duplicate["preview"]["sections"]] == [
        s["type"] for s in original["preview"]["sections"]
    ]
    assert duplicate["preview"]["site"]["name"] == "Chai Point Koramangala copy"

    # The free plan's three sites: the third duplicate is refused.
    assert (await db_client.post(f"/sites/{sid}/duplicate")).status_code == 201
    assert (await db_client.post(f"/sites/{sid}/duplicate")).status_code == 402


async def test_a_duplicate_gets_its_own_copies_of_uploaded_images(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession
) -> None:
    import uuid

    from app.models import Upload
    from app.services import uploads
    from tests.settings import make_settings

    sid = uuid.UUID(await cafe(db_client))
    row = Upload(site_id=sid, content_type="image/png", data=b"png", width=1, height=1)
    db.add(row)
    await db.commit()
    url = f"/api/media/{row.id}.png"
    content = {"sections": [{"props": {"image": {"url": url}, "bg": "/templates/cafe/hero.jpg"}}]}
    copied, rows = await uploads.copy_images(db, content, sid, uuid.uuid4(), make_settings())
    new_url = copied["sections"][0]["props"]["image"]["url"]
    assert new_url == f"/api/media/{rows[0].id}.png" and new_url != url
    assert copied["sections"][0]["props"]["bg"] == "/templates/cafe/hero.jpg"  # shared files stay
    assert rows[0].data == b"png"
