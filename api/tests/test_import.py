"""Milestone 4.1, D4: import. The proof is the round trip: export → import → export gives the same
site (same document, same images), and every malformed upload is refused before it is stored."""

import io
import json
import uuid
import zipfile

import pytest
from httpx import AsyncClient
from PIL import Image
from pycrdt import Doc
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import crdt, documents, export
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


async def test_a_photo_only_a_saved_style_uses_survives_export_import_and_duplicate(
    db_client: AsyncClient,
    seeded: AsyncSession,
    db: AsyncSession,
    web: FakeWeb,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = await cafe(db_client)
    url = await upload(db_client, sid, png())
    style = {"id": "i_a", "name": "Photo", "design": {"bg": "photo", "bgPhoto": {"url": url}}}
    doc = Doc()
    crdt.saved_styles(doc).append(crdt.to_y(style))
    await documents.append(db, uuid.UUID(sid), [documents.b64(doc.get_update())], None)

    first = await exported(db_client, sid)
    a = json.loads(first["pagecraft.json"])
    assert a["content"]["site"]["styles"] == [style]
    assert a["images"][url] in first
    assert "styles" not in web.rendered[-1]["content"]["site"]  # the page has no use for them

    res = await post_import(db_client, export.zip_bytes(first), slug="chai-again")
    assert res.status_code == 201, res.text
    copy = await db_client.post(f"/sites/{sid}/duplicate")
    assert copy.status_code == 201, copy.text
    for new in (res.json()["id"], copy.json()["id"]):
        b = json.loads((await exported(db_client, new))["pagecraft.json"])
        (kept,) = b["content"]["site"]["styles"]
        theirs = kept["design"]["bgPhoto"]["url"]
        assert kept["name"] == "Photo" and theirs.startswith("/api/media/") and theirs != url
        assert theirs in b["images"]

    # Too big for the zip: the page doesn't show it, so it isn't counted among its linked images.
    others = sum(len(v) for n, v in first.items() if n.startswith("images/")) - len(
        first[a["images"][url]]
    )
    monkeypatch.setattr(export, "IMAGE_BUDGET", others)
    res = await db_client.get(f"/sites/{sid}/export.zip")
    assert res.status_code == 200 and res.headers["x-pagecraft-linked-images"] == "0"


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


async def test_import_errors_read_as_plain_words(
    db_client: AsyncClient, seeded: AsyncSession, web: FakeWeb
) -> None:
    """UI M3: no validation-library phrases, no em-dash, the section named once."""
    sid = await cafe(db_client)
    doc = json.loads((await exported(db_client, sid))["pagecraft.json"])

    long = json.loads(json.dumps(doc))
    hero = next(s for s in long["content"]["sections"] if s["type"] == "hero")
    hero["props"]["headline"] = "x" * 500
    res = await post_import(db_client, json.dumps(long).encode(), "pagecraft.json")
    assert res.json()["error"]["message"] == "The Hero headline is 500 characters; the limit is 90"

    odd = json.loads(json.dumps(doc))
    odd["content"]["sections"][1]["type"] = "carousel"
    res = await post_import(db_client, json.dumps(odd).encode(), "pagecraft.json")
    assert res.json()["error"]["message"] == "Section 2 has an unknown type (carousel)"


async def test_import_checks_everything_before_storing_an_image(
    db_client: AsyncClient,
    seeded: AsyncSession,
    db: AsyncSession,
    web: FakeWeb,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M3 (the rv4 probe): at the plan limit nothing reaches Blob, and each stored image counts
    against the per-user upload limit."""
    from app.models import RateHit
    from app.services import sites as sites_service
    from app.services import uploads

    sid = await cafe(db_client)
    data = export.zip_bytes(await exported(db_client, sid))
    stored: list[str] = []

    async def fake_store(_db, site_id, image, _settings, **_):  # type: ignore[no-untyped-def]
        stored.append(str(site_id))
        return f"/api/media/{uuid.uuid4()}.{image.ext}"

    monkeypatch.setattr(uploads, "store", fake_store)
    app_settings = db_client._transport.app.state.settings  # type: ignore[attr-defined]
    monkeypatch.setattr(app_settings, "blob_read_write_token", SecretStr("vercel_blob_rw_s1_x"))

    res = await post_import(db_client, data)
    assert res.status_code == 201, res.text
    count = len(stored)
    assert count > 0
    hits = (await db.execute(select(RateHit).where(RateHit.key.like("upload:%")))).all()
    assert len(hits) == count

    for i in range(sites_service.FREE_SITE_LIMIT - 2):
        await db_client.post("/sites", json={"name": f"S{i}", "template": "cafe"})
    res = await post_import(db_client, data)
    assert res.status_code == 402 and res.json()["error"]["code"] == "plan_limit"
    assert len(stored) == count  # nothing stored for the refused import


async def test_import_bounds_the_decoding_work(
    db_client: AsyncClient, seeded: AsyncSession, web: FakeWeb, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M4: image count and total pixels are checked from the headers, before any decode; the
    preview (dry run) checks each image is really one too (UI M2)."""
    from app.services import imports, uploads

    sid = await cafe(db_client)
    good = await exported(db_client, sid)
    data = export.zip_bytes(good)
    decoded: list[int] = []
    real = uploads.process
    monkeypatch.setattr(uploads, "process", lambda b: decoded.append(1) or real(b))

    monkeypatch.setattr(imports, "MAX_IMAGES", 2)
    res = await post_import(db_client, data, dry_run="true")
    assert res.status_code == 422 and "images" in res.json()["error"]["message"]
    monkeypatch.setattr(imports, "MAX_IMAGES", 40)

    monkeypatch.setattr(imports, "MAX_TOTAL_PIXELS", 100)  # the test photos are 8×6 each
    res = await post_import(db_client, data)
    assert res.status_code == 422 and "pixels" in res.json()["error"]["message"]
    assert decoded == []

    # A file in images/ that isn't a picture is caught by the preview, not at Create.
    doc = json.loads(good["pagecraft.json"])
    doc["images"] = {u: "images/1.jpg" for u in list(doc["images"])[:1]}
    fake = make_zip({"pagecraft.json": json.dumps(doc).encode(), "images/1.jpg": b"GIF89a..."})
    res = await post_import(db_client, fake, dry_run="true")
    assert res.status_code == 422 and "images/1.jpg" in res.json()["error"]["message"]


async def test_a_lying_zip_header_cannot_inflate(
    db_client: AsyncClient, seeded: AsyncSession, web: FakeWeb
) -> None:
    """L5: the central directory says 10 bytes; the entry holds 5 MB. Reads stop at the
    declared size, and the CRC then fails, so it's refused as unreadable."""
    sid = await cafe(db_client)
    good = await exported(db_client, sid)
    data = bytearray(
        make_zip({"pagecraft.json": good["pagecraft.json"], "images/1.jpg": b"\0" * 5_000_000})
    )
    at = data.rfind(b"PK\x01\x02")  # the last central directory entry: images/1.jpg
    data[at + 24 : at + 28] = (10).to_bytes(4, "little")
    res = await post_import(db_client, bytes(data))
    assert res.status_code == 422 and res.json()["error"]["code"] == "invalid_export"
