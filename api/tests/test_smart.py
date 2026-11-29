"""Milestone 3.1. A4: AI copy suggestions (Gemini is mocked; CI has no key) respect the field's
length limit, are capped per user / per demo / overall, and change nothing by themselves.
A5: comments, and a comment posted in one tab reaches the other over the stream. A6: duplicate."""

from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import copy_ai
from tests.live import collect, sse
from tests.test_invites import sign_up

pytestmark = pytest.mark.db


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    return {"gemini_api_key": "test-key"}


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """What the API asks the model, answered with one suggestion too long for a headline."""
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
    capped = await db_client.post(f"/sites/{sid}/ai/rewrite", json=REWRITE)
    assert capped.status_code == 429
    assert "daily limit" in capped.text and "24 hours" in capped.text  # not "a few minutes"

    # Real accounts share their own ceiling: the demo's calls didn't use it up.
    monkeypatch.setattr(copy_ai, "ALL_PER_DAY", 1)
    real = await cafe(db_client)
    assert (await db_client.post(f"/sites/{real}/ai/rewrite", json=REWRITE)).status_code == 200
    assert (await db_client.post(f"/sites/{real}/ai/rewrite", json=REWRITE)).status_code == 429


async def test_real_accounts_from_one_address_share_a_daily_cap(
    db_client: AsyncClient, seeded: AsyncSession, claude: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    """L2: throwaway accounts from one address can't drain everyone's ceiling."""
    monkeypatch.setattr(copy_ai, "USER_IP_PER_DAY", 1)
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


class FakeGemini:
    """Stands in for `genai.Client`: each model answers with a reply text or raises."""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers, self.asked, self.closed = answers, [], False
        self.aio = self
        self.models = self

    def __call__(self, **kwargs: Any) -> "FakeGemini":
        self.options = kwargs["http_options"]
        return self

    async def generate_content(self, *, model: str, contents: str, config: Any) -> Any:
        from types import SimpleNamespace

        self.asked.append(model)
        answer = self.answers[model]
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(text=answer)

    async def aclose(self) -> None:
        self.closed = True


def gemini_error(code: int, status: str) -> Exception:
    from google.genai import errors

    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {"error": {"code": code, "status": status, "message": "quota"}})


OK = '{"suggestions": ["Fresh kaapi daily"]}'
BUSY = "The AI is busy right now. Try again in a minute"
FAILED = "The AI couldn't answer just now. Try again"


@pytest.mark.parametrize(
    ("primary", "fallback", "outcome"),
    [
        (OK, OK, ["Fresh kaapi daily"]),
        (gemini_error(503, "UNAVAILABLE"), OK, ["Fresh kaapi daily"]),  # the fallback answers
        (gemini_error(429, "RESOURCE_EXHAUSTED"), gemini_error(429, "RESOURCE_EXHAUSTED"), BUSY),
        (gemini_error(503, "UNAVAILABLE"), gemini_error(429, "RESOURCE_EXHAUSTED"), BUSY),
        (gemini_error(400, "INVALID_ARGUMENT"), gemini_error(500, "INTERNAL"), FAILED),
        (httpx.ConnectError("down"), httpx.ReadTimeout("slow"), FAILED),
        ("not json", "not json", FAILED),
        ("", "", "The AI had no suggestions for this text. Try a new brief"),
    ],
)
async def test_gemini_answers_or_fails_honestly(
    monkeypatch: pytest.MonkeyPatch, primary: Any, fallback: Any, outcome: Any
) -> None:
    from google import genai

    from app.errors import ApiError
    from tests.settings import make_settings

    fake = FakeGemini({"m1": primary, "m2": fallback})
    monkeypatch.setattr(genai, "Client", fake)
    settings = make_settings(gemini_api_key="test-key", ai_model="m1", ai_model_fallback="m2")
    if isinstance(outcome, list):
        assert await copy_ai.ask(settings, copy_ai.SYSTEM, "prompt") == outcome
    else:
        with pytest.raises(ApiError) as caught:
            await copy_ai.ask(settings, copy_ai.SYSTEM, "prompt")
        assert caught.value.code == "unavailable" and caught.value.message == outcome
    # One retry, on the fallback, and only when the call itself failed.
    assert fake.asked == (["m1"] if isinstance(primary, str) else ["m1", "m2"])
    assert fake.closed and fake.options.timeout == copy_ai.TIMEOUT_MS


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


STORE = "Store1AbC"  # the store id inside a Blob token: vercel_blob_rw_<store>_<secret>
BLOB_TOKEN = f"vercel_blob_rw_{STORE}_secret"


def png() -> bytes:
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (4, 4), "orange").save(out, "PNG")
    return out.getvalue()


async def duplicate_with(db: AsyncSession, content: dict, src: Any, body: bytes, kind: str):
    """copy_images against a fake Blob: every request it sends, and the content it returns."""
    import uuid

    import httpx

    from app.services import uploads
    from tests.settings import make_settings

    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        if req.method == "GET":
            return httpx.Response(200, content=body, headers={"content-type": kind})
        return httpx.Response(
            200,
            json={"url": f"https://{STORE.lower()}.public.blob.vercel-storage.com/sites/new/a.jpg"},
        )

    settings = make_settings(blob_read_write_token=BLOB_TOKEN)
    out, _ = await uploads.copy_images(
        db, content, src, uuid.uuid4(), settings, transport=httpx.MockTransport(handler)
    )
    return seen, out


async def test_duplicate_never_fetches_urls_outside_our_own_blob_images(db: AsyncSession) -> None:
    """H2 (rv3 probe): only image fields, only https on our own store under the source site."""
    import uuid

    src, other = uuid.uuid4(), uuid.uuid4()
    host = f"{STORE.lower()}.public.blob.vercel-storage.com"
    hostile = [
        f"http://169.254.169.254/sites/{src}/latest.html",
        f"https://evil.example/sites/{src}/a.png",
        f"https://{host}.evil.example/sites/{src}/a.png",
        f"https://{host}@evil.example/sites/{src}/a.png",
        f"https://otherstore.public.blob.vercel-storage.com/sites/{src}/a.png",
        f"http://{host}/sites/{src}/a.png",
        f"https://{host}:8443/sites/{src}/a.png",
        f"https://{host}/sites/{other}/a.png",
        f"https://{host}/sites/{src}/../{other}/a.png",
    ]
    content = {
        "site": {"name": hostile[0], "seo": {"og_image": hostile[1]}},
        "sections": [
            {
                "props": {
                    "headline": hostile[0],
                    "cta": {"href": f"https://{host}/sites/{src}/a.png"},
                }
            },
            *({"props": {"image": {"url": u, "alt": "x"}}} for u in hostile),
        ],
    }
    seen, out = await duplicate_with(db, content, src, png(), "image/png")
    assert seen == [] and out == content


async def test_duplicate_copies_our_blob_images_only_when_they_are_images(
    db: AsyncSession,
) -> None:
    import uuid

    src = uuid.uuid4()
    url = f"https://{STORE.lower()}.public.blob.vercel-storage.com/sites/{src}/a.html"
    content = {"site": {"seo": {"og_image": url}}, "sections": [{"props": {"image": {"url": url}}}]}

    seen, out = await duplicate_with(db, content, src, b"<script>alert(1)</script>", "text/html")
    assert [r.method for r in seen] == ["GET"] and out == content  # not an image: left as is

    from app.services import uploads

    seen, out = await duplicate_with(db, content, src, b"\0" * (uploads.MAX_BYTES + 1), "image/png")
    assert [r.method for r in seen] == ["GET"] and out == content  # too big: never stored

    seen, out = await duplicate_with(db, content, src, png(), "text/html")
    assert [r.method for r in seen] == ["GET", "PUT"]  # one fetch for both fields
    assert seen[1].headers["x-content-type"] == "image/jpeg"  # re-encoded, type from the bytes
    assert seen[1].url.path.startswith("/sites/") and seen[1].url.path.endswith(".jpg")
    assert out["sections"][0]["props"]["image"]["url"].endswith("/sites/new/a.jpg")
    assert out["site"]["seo"]["og_image"] == out["sections"][0]["props"]["image"]["url"]
