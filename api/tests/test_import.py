"""Milestone 4.1, D4: import. The proof is the round trip: export → import → export gives the same
site (same document, same images), and every malformed upload is refused before it is stored."""

import io
import json
import zipfile

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import export
from tests import test_export
from tests.test_export import SEO, FakeWeb, cafe, png, set_hero_image, unzip, upload
from tests.test_invites import sign_up

pytestmark = pytest.mark.db

# The export tests' fixtures: web's renderer mocked, the render secret set.
settings_overrides = test_export.settings_overrides
web = test_export.web


def same_site(doc: dict) -> dict:
    """What makes two exports the same site: the document with each image named by its file
    in the zip (an import stores its own copies, so the URLs differ), the SEO and template."""
    names = doc["images"]
    return {
        "content": export.rewrite(doc["content"], lambda u: names.get(u, u)),
        "seo": doc["seo"],
        "template": doc["template"],
    }


async def post_import(client: AsyncClient, data: bytes, name: str = "site.zip", **form: str):
    return await client.post("/sites/import", data=form, files={"file": (name, data)})


def make_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, data in entries.items():
            zf.writestr(path, data)
    return buf.getvalue()


async def exported(client: AsyncClient, sid: str) -> dict[str, bytes]:
    res = await client.get(f"/sites/{sid}/export.zip")
    assert res.status_code == 200, res.text
    return unzip(res.content)


async def test_export_import_roundtrip(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession, web: FakeWeb
) -> None:
    sid = await cafe(db_client)
    url = await upload(db_client, sid, png())
    await set_hero_image(db, sid, url)
    res = await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
    assert res.status_code == 200, res.text
    first = await exported(db_client, sid)
    data = export.zip_bytes(first)

    # Dry run: the export's address is taken (by the original), so a free one is suggested.
    res = await post_import(db_client, data, dry_run="true")
    assert res.status_code == 200, res.text
    preview = res.json()
    assert preview["name"] == "Chai Point" and preview["slug"] == "chai-point"
    assert preview["available"] is False and preview["suggestion"] == "chai-point-2"
    assert preview["images"] == len([n for n in first if n.startswith("images/")])

    res = await post_import(db_client, data, slug=preview["suggestion"])
    assert res.status_code == 201, res.text
    card = res.json()
    assert card["slug"] == "chai-point-2" and card["status"] == "draft" and card["id"] != sid

    second = await exported(db_client, card["id"])
    a, b = json.loads(first["pagecraft.json"]), json.loads(second["pagecraft.json"])
    assert same_site(a) == same_site(b)
    assert set(a["images"].values()) == set(b["images"].values())
    # The copy has its own image (not the original's URL), the same picture.
    assert url not in b["images"] and any(u.startswith("/api/media/") for u in b["images"])
    for path in a["images"].values():
        with Image.open(io.BytesIO(first[path])) as x, Image.open(io.BytesIO(second[path])) as y:
            assert x.size == y.size


async def test_a_bare_pagecraft_json_imports_too(
    db_client: AsyncClient, seeded: AsyncSession, web: FakeWeb
) -> None:
    """An export from another site version (no zip, older version number) still imports."""
    sid = await cafe(db_client)
    doc = json.loads((await exported(db_client, sid))["pagecraft.json"])
    doc["version"] = 7
    res = await post_import(db_client, json.dumps(doc).encode(), "pagecraft.json")
    assert res.status_code == 201, res.text
    assert res.json()["name"] == "Chai Point" and res.json()["slug"] == "chai-point-2"


async def test_import_refuses_what_it_cannot_trust(
    db_client: AsyncClient, seeded: AsyncSession, web: FakeWeb
) -> None:
    sid = await cafe(db_client)
    good = await exported(db_client, sid)
    doc = json.loads(good["pagecraft.json"])

    async def refused(data: bytes, status: int = 422) -> dict:
        res = await post_import(db_client, data)
        assert res.status_code == status, res.text
        return res.json()["error"]

    assert (await refused(b"not a zip or json"))["code"] == "invalid_export"
    assert (await refused(make_zip({"index.html": b"<p>hi</p>"})))["code"] == "invalid_export"
    assert (await refused(json.dumps({"format": "other"}).encode()))["code"] == "invalid_export"

    # Content that wouldn't publish is refused, naming the section.
    bad = json.loads(json.dumps(doc))
    hero = next(s for s in bad["content"]["sections"] if s["type"] == "hero")
    hero["props"]["headline"] = "x" * 500
    err = await refused(json.dumps(bad).encode())
    assert err["details"]["section_id"] == hero["id"] and "Hero" in err["message"]

    # A zip bomb: tiny on the wire, huge unpacked.
    bomb = make_zip({"pagecraft.json": good["pagecraft.json"], "images/1.jpg": b"\0" * 60_000_000})
    assert len(bomb) < 200_000
    assert "too big" in (await refused(bomb))["message"]

    # Paths that climb out of the zip.
    assert (await refused(make_zip({"pagecraft.json": good["pagecraft.json"], "../evil": b"x"})))[
        "code"
    ] == "invalid_export"

    # An "image" that isn't one.
    fake = json.loads(json.dumps(doc))
    fake["images"] = {u: "images/1.jpg" for u in list(fake["images"])[:1]}
    html = make_zip(
        {"pagecraft.json": json.dumps(fake).encode(), "images/1.jpg": b"<script>alert(1)</script>"}
    )
    assert "images/1.jpg" in (await refused(html))["message"]

    # Bigger than a request can be on Vercel.
    assert (await refused(b"PK" + b"\0" * (4 * 1024 * 1024 + 10), 413))["code"] == "file_too_large"

    # Nothing above created a site.
    assert len((await db_client.get("/sites")).json()["sites"]) == 1


async def test_import_keeps_the_plan_limit(
    db_client: AsyncClient, seeded: AsyncSession, web: FakeWeb
) -> None:
    sid = await cafe(db_client)
    data = (await exported(db_client, sid))["pagecraft.json"]
    for _ in range(2):
        assert (await post_import(db_client, data, "pagecraft.json")).status_code == 201
    assert (await post_import(db_client, data, "pagecraft.json")).status_code == 402
    await sign_up(db_client, "ravi@example.in", "Ravi")  # strangers just get their own copy
    assert (await post_import(db_client, data, "pagecraft.json")).status_code == 201
