"""Milestone 4.1, D3: the static export (zip) and the GitHub push. web's renderer and GitHub are
mocked with httpx.MockTransport: CI has neither, and the Git Data API flow is what's tested."""

import base64
import io
import json
import re
import uuid
import zipfile
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from pycrdt import Array, Map
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GithubConnection
from app.sections import validate_content
from app.services import documents, export, github
from tests.test_invites import sign_up

pytestmark = pytest.mark.db

SECRET = "render-secret"
WEB = "http://web.test"  # http: the test client only sends non-secure cookies
SEO = {"title": "Chai Point", "description": "Filter coffee in Indiranagar", "og_image": ""}


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    return {
        "revalidate_secret": SECRET,
        "web_url": WEB,
        "github_client_id": "gh-client",
        "github_client_secret": "gh-secret",
    }


def png(colour: str = "orange") -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (8, 6), colour).save(out, "PNG")
    return out.getvalue()


def image_srcs(content: dict[str, Any]) -> list[str]:
    found: list[str] = []

    def walk(v: Any) -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                if k in ("url", "og_image") and isinstance(x, str) and x:
                    found.append(x)
                else:
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(content)
    return found


class FakeWeb:
    """web's `/api/export` (renders the images it is given as <img>) and `/templates/*`."""

    def __init__(self) -> None:
        self.seen: list[httpx.Request] = []
        self.rendered: list[dict[str, Any]] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.seen.append(req)
        if req.url.host != "web.test":
            return httpx.Response(599)  # anything else is a bug the test asserts on
        if req.method == "POST" and req.url.path == "/api/export":
            body = json.loads(req.content)
            if body.get("secret") != SECRET:
                return httpx.Response(401)
            self.rendered.append(body)
            imgs = "".join(f'<img src="{u}" alt="">' for u in image_srcs(body["content"]))
            woff = base64.b64encode(b"wOF2-font").decode()
            return httpx.Response(
                200,
                json={
                    "html": f"<!doctype html><html><body><main class='pc-site'>{imgs}</main>"
                    "</body></html>",
                    "css": ".pc-site{color:red}",
                    "fonts": {"fonts/inter-400-600.woff2": woff},
                },
            )
        if req.method == "GET" and req.url.path.startswith("/templates/"):
            return httpx.Response(200, content=png("teal"), headers={"content-type": "image/jpeg"})
        return httpx.Response(404)


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> FakeWeb:
    fake = FakeWeb()
    monkeypatch.setattr(export, "TRANSPORT", httpx.MockTransport(fake))
    return fake


async def cafe(client: AsyncClient, address: str = "asha@example.in") -> str:
    await sign_up(client, address)
    res = await client.post("/sites", json={"name": "Chai Point", "template": "cafe"})
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def set_hero_image(db: AsyncSession, site_id: str, url: str) -> None:
    def edit(_site: Map, sections: Array) -> None:
        for s in sections:
            if s["type"] == "hero":
                s["props"]["image"]["url"] = url

    await documents.server_edit(db, uuid.UUID(site_id), edit, None)
    await db.commit()


async def upload(client: AsyncClient, site_id: str, data: bytes) -> str:
    res = await client.post(
        "/uploads", data={"site_id": site_id}, files={"file": ("a.png", data, "image/png")}
    )
    assert res.status_code == 201, res.text
    return res.json()["url"]


def unzip(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return {n: zf.read(n) for n in zf.namelist()}


async def test_export_contains(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession, web: FakeWeb
) -> None:
    """index.html, styles.css, fonts, images, sitemap/robots and pagecraft.json; nothing in
    the page still points at Pagecraft (Blob, /api/media, /templates)."""
    sid = await cafe(db_client)
    url = await upload(db_client, sid, png())
    await set_hero_image(db, sid, url)
    res = await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
    assert res.status_code == 200, res.text

    res = await db_client.get(f"/sites/{sid}/export.zip")
    assert res.status_code == 200, res.text
    assert res.headers["content-type"] == "application/zip"
    assert 'filename="chai-point.zip"' in res.headers["content-disposition"]
    files = unzip(res.content)

    for name in ("index.html", "styles.css", "pagecraft.json", "sitemap.xml", "robots.txt"):
        assert name in files, name
    assert "README.md" in files and "fonts/inter-400-600.woff2" in files
    images = [n for n in files if n.startswith("images/")]
    assert images, files.keys()
    html = files["index.html"].decode()
    assert not re.search(r"blob\.vercel-storage\.com|/api/media/|/templates/", html)
    assert all(f'src="{n}"' in html for n in images)

    doc = json.loads(files["pagecraft.json"])
    assert doc["format"] == "pagecraft" and doc["version"] == 1 and doc["slug"] == "chai-point"
    assert validate_content(doc["content"]) == doc["content"]  # validates as published
    assert doc["seo"] == SEO and doc["template"] == "cafe"
    assert url in doc["images"] and doc["images"][url] in files
    assert set(doc["images"].values()) == set(images)
    assert b"chai-point" in files["sitemap.xml"] and b"Sitemap:" in files["robots.txt"]

    # The renderer got the rewritten content, the badge (free plan) and the secret.
    assert web.rendered[0]["badge"] is True
    assert all(u.startswith("images/") for u in image_srcs(web.rendered[0]["content"]))
    # Only web was ever called: our own uploads are read from the database.
    assert {r.url.host for r in web.seen} == {"web.test"}


async def test_a_photo_heavy_export_stays_downloadable_and_importable(
    db_client: AsyncClient, seeded: AsyncSession, web: FakeWeb, monkeypatch: pytest.MonkeyPatch
) -> None:
    """H2: images go in until the budget, the rest stay linked at their Pagecraft address, so
    the zip always fits Vercel's 4.5 MB response and import's 4 MB upload."""
    from app.services import imports

    assert export.IMAGE_BUDGET + 512 * 1024 <= imports.MAX_UPLOAD  # room for page, fonts, json
    sid = await cafe(db_client)
    full = unzip((await db_client.get(f"/sites/{sid}/export.zip")).content)
    sizes = sorted(len(v) for n, v in full.items() if n.startswith("images/"))
    monkeypatch.setattr(export, "IMAGE_BUDGET", sizes[0] + sizes[1])  # room for two

    res = await db_client.get(f"/sites/{sid}/export.zip")
    assert res.status_code == 200, res.text
    files = unzip(res.content)
    images = [n for n in files if n.startswith("images/")]
    linked = int(res.headers["x-pagecraft-linked-images"])
    assert len(images) == 2 and linked > 0 and len(files) + linked == len(full)
    html = files["index.html"].decode()
    assert html.count(f"{WEB}/templates/") == linked  # absolute: they load from Pagecraft
    assert f"{linked} images" in files["README.md"].decode()
    doc = json.loads(files["pagecraft.json"])
    assert sorted(doc["images"].values()) == sorted(images)

    res = await db_client.post(
        "/sites/import", data={"dry_run": "true"}, files={"file": ("s.zip", res.content)}
    )
    assert res.status_code == 200 and res.json()["images"] == 2, res.text


async def test_export_never_fetches_foreign_urls(db: AsyncSession, seeded: AsyncSession) -> None:
    """An image on another Blob store, or under another site, is left as a link, never fetched."""
    from tests.settings import make_settings

    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, content=png())

    site_id = uuid.uuid4()
    store = "mystore"
    settings = make_settings(
        blob_read_write_token=f"vercel_blob_rw_{store}_x", web_url=WEB, revalidate_secret=SECRET
    )
    foreign = [
        "https://otherstore.public.blob.vercel-storage.com/sites/x/a.jpg",
        f"https://{store}.public.blob.vercel-storage.com/sites/{uuid.uuid4()}/a.jpg",
        f"/api/media/{uuid.uuid4()}.jpg",  # not this site's upload
    ]
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        for u in foreign:
            assert await export.fetch(db, client, u, site_id, settings) is None
    assert seen == []


async def test_export_needs_the_render_secret(
    db_client: AsyncClient, seeded: AsyncSession, app: Any, web: FakeWeb
) -> None:
    sid = await cafe(db_client)
    app.state.settings.revalidate_secret = None
    res = await db_client.get(f"/sites/{sid}/export.zip")
    assert res.status_code == 503 and web.seen == []


async def test_strangers_cannot_export(
    db_client: AsyncClient, seeded: AsyncSession, web: FakeWeb
) -> None:
    sid = await cafe(db_client)
    await sign_up(db_client, "ravi@example.in", "Ravi")
    assert (await db_client.get(f"/sites/{sid}/export.zip")).status_code == 404


# --- GitHub push --------------------------------------------------------------------------------


class FakeGithub:
    """Just enough of api.github.com's Git Data API: blobs, trees, commits and one branch."""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.ref: str | None = "c0"  # the auto_init commit
        self.commits: dict[str, dict[str, Any]] = {"c0": {"tree": "t0", "parents": []}}
        self.trees: dict[str, list[dict[str, Any]]] = {}
        self.blobs: dict[str, bytes] = {}
        self.calls: list[str] = []
        self.auth: set[str] = set()
        self.contents: list[str] | None = None  # the repo's root; None = empty (auto_init only)
        self.token_reply: httpx.Response | None = None
        self.broken = False  # 2xx answers without the keys a push needs

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(f"{req.method} {req.url.path}")
        if req.url.host == "github.com" and req.url.path == "/login/oauth/access_token":
            return self.token_reply or httpx.Response(
                200, json={"access_token": "gho_fresh", "scope": "public_repo"}
            )
        assert req.url.host == "api.github.com", req.url
        self.auth.add(req.headers.get("authorization", ""))
        if self.status != 200:
            return httpx.Response(self.status, json={"message": "Bad credentials"})
        path, body = req.url.path, json.loads(req.content or b"null")
        repo = "/repos/asha-gh/chai-point-site"
        if path == "/user":
            return httpx.Response(200, json={"login": "asha-gh"})
        if path == "/applications/gh-client/grant" and req.method == "DELETE":
            return httpx.Response(204)
        if self.broken:
            return httpx.Response(200, content=b"<html>unicorn</html>")
        if path == f"{repo}/contents/":
            if self.contents is None:
                return httpx.Response(404, json={"message": "This repository is empty."})
            return httpx.Response(200, json=[{"name": n} for n in self.contents])
        if path == "/user/repos" and req.method == "GET":
            return httpx.Response(200, json=[{"full_name": "asha-gh/old-site"}])
        if path == repo:
            return httpx.Response(
                200,
                json={
                    "full_name": "asha-gh/chai-point-site",
                    "default_branch": "main",
                    "permissions": {"push": True},
                    "html_url": "https://github.com/x",
                },
            )
        if path == f"{repo}/git/ref/heads/main":
            return httpx.Response(200, json={"object": {"sha": self.ref}})
        if path == f"{repo}/git/blobs":
            sha = f"b{len(self.blobs)}"
            self.blobs[sha] = base64.b64decode(body["content"])
            return httpx.Response(201, json={"sha": sha})
        if path == f"{repo}/git/trees":
            sha = f"t{len(self.trees) + 1}"
            self.trees[sha] = body["tree"]
            return httpx.Response(201, json={"sha": sha})
        if path == f"{repo}/git/commits":
            sha = f"c{len(self.commits)}"
            self.commits[sha] = body
            return httpx.Response(201, json={"sha": sha, "html_url": f"https://github.com/c/{sha}"})
        if path == f"{repo}/git/refs/heads/main" and req.method == "PATCH":
            assert body["force"] is False
            self.ref = body["sha"]
            return httpx.Response(200, json={"object": {"sha": self.ref}})
        return httpx.Response(404, json={"message": "Not Found"})


@pytest.fixture
def gh(monkeypatch: pytest.MonkeyPatch) -> FakeGithub:
    fake = FakeGithub()
    monkeypatch.setattr(github, "TRANSPORT", httpx.MockTransport(fake))
    return fake


async def connect(db: AsyncSession, address: str = "asha@example.in") -> None:
    from app.models import User

    user = (await db.execute(select(User).where(User.email == address))).scalar_one()
    await github.save_connection(db, gh_settings(), user.id, "asha-gh", "gho_secret_token")


async def test_two_publishes_make_two_commits(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession, web: FakeWeb, gh: FakeGithub
) -> None:
    """blobs → tree → commit → ref, once per publish; the second commit's parent is the first."""
    sid = await cafe(db_client)
    await connect(db)
    stored = (await db.execute(select(GithubConnection))).scalar_one()
    assert b"gho_secret_token" not in stored.token_enc  # encrypted at rest

    res = await db_client.post(
        f"/sites/{sid}/github", json={"repo": "asha-gh/chai-point-site", "push_on_publish": True}
    )
    assert res.status_code == 200, res.text
    assert res.json()["repo"] == "asha-gh/chai-point-site" and res.json()["push_on_publish"]

    for _ in range(2):
        res = await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
        assert res.status_code == 200, res.text
        assert res.json()["github"]["ok"] is True

    assert gh.ref == "c2"
    assert gh.commits["c1"]["parents"] == ["c0"] and gh.commits["c2"]["parents"] == ["c1"]
    assert gh.commits["c2"]["message"] == "Publish v2: Chai Point"
    paths = {e["path"] for e in gh.trees[gh.commits["c2"]["tree"]]}
    assert {"index.html", "styles.css", "pagecraft.json", "README.md"} <= paths
    assert gh.auth == {"Bearer gho_secret_token"}

    status = (await db_client.get(f"/sites/{sid}/github")).json()
    assert status["login"] == "asha-gh" and status["last"]["ok"] is True
    assert status["last"]["version"] == 2 and status["last"]["url"].endswith("/c2")


async def test_a_revoked_token_never_blocks_publish(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession, web: FakeWeb, gh: FakeGithub
) -> None:
    sid = await cafe(db_client)
    await connect(db)
    res = await db_client.post(
        f"/sites/{sid}/github", json={"repo": "asha-gh/chai-point-site", "push_on_publish": True}
    )
    assert res.status_code == 200
    gh.status = 401
    res = await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
    assert res.status_code == 200, res.text
    assert res.json()["github"]["ok"] is False
    status = (await db_client.get(f"/sites/{sid}/github")).json()
    assert status["push_on_publish"] is False and status["login"] is None  # reconnect needed
    assert "reconnect" in status["last"]["message"].lower()


async def test_github_is_hidden_until_configured(
    db_client: AsyncClient, seeded: AsyncSession, app: Any
) -> None:
    sid = await cafe(db_client)
    app.state.settings.github_client_id = None
    status = (await db_client.get(f"/sites/{sid}/github")).json()
    assert status["available"] is False
    assert (await db_client.get(f"/auth/github?site_id={sid}")).status_code == 503


async def test_oauth_connects_with_a_matching_state_only(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession, gh: FakeGithub
) -> None:
    sid = await cafe(db_client)
    res = await db_client.get(f"/auth/github?site_id={sid}")
    assert res.status_code == 302
    to = httpx.URL(res.headers["location"])
    assert to.host == "github.com" and to.params["client_id"] == "gh-client"
    assert to.params["scope"] == "public_repo"  # L1: the repos it makes are public
    state = to.params["state"]

    bad = await db_client.get("/auth/github/callback", params={"code": "x", "state": "forged"})
    assert bad.status_code == 302 and "github=error" in bad.headers["location"]
    assert (await db.execute(select(GithubConnection))).first() is None

    # The browser drops the state cookie after any callback, so start again.
    res = await db_client.get(f"/auth/github?site_id={sid}")
    state = httpx.URL(res.headers["location"]).params["state"]
    res = await db_client.get("/auth/github/callback", params={"code": "abc", "state": state})
    assert res.status_code == 302
    assert res.headers["location"] == f"{WEB}/sites/{sid}/settings?github=connected#export"
    conn = (await db.execute(select(GithubConnection))).scalar_one()
    assert conn.login == "asha-gh"
    assert github.decrypt(gh_settings(), conn.token_enc) == "gho_fresh"

    status = (await db_client.get(f"/sites/{sid}/github")).json()
    assert status["repos"] == ["asha-gh/old-site"]
    gh.calls.clear()
    assert (await db_client.delete("/auth/github")).status_code == 204
    assert (await db.execute(select(GithubConnection))).first() is None
    assert "DELETE /applications/gh-client/grant" in gh.calls  # L1: revoked on GitHub too


def gh_settings() -> Any:
    from tests.settings import make_settings

    return make_settings(github_client_secret="gh-secret")


async def test_a_repo_that_isnt_pagecraft_needs_a_confirm(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession, web: FakeWeb, gh: FakeGithub
) -> None:
    """M6: a push makes the repo exactly the export, so an existing repo with other files is
    only used after the owner confirms, and two sites never share one."""
    sid = await cafe(db_client)
    await connect(db)
    repo = {"repo": "asha-gh/chai-point-site", "push_on_publish": True}
    gh.contents = ["src", "package.json", "CNAME"]
    res = await db_client.post(f"/sites/{sid}/github", json=repo)
    assert res.status_code == 409 and res.json()["error"]["code"] == "repo_not_empty"
    assert "replaces everything" in res.json()["error"]["message"]
    assert (await db_client.get(f"/sites/{sid}/github")).json()["repo"] is None

    res = await db_client.post(f"/sites/{sid}/github", json={**repo, "replace": True})
    assert res.status_code == 200, res.text

    gh.contents = ["index.html", "pagecraft.json", "README.md"]  # an earlier export: fine
    other = (await db_client.post("/sites", json={"name": "Second", "template": "cafe"})).json()
    res = await db_client.post(f"/sites/{sid}/github", json=repo)
    assert res.status_code == 200, res.text
    res = await db_client.post(f"/sites/{other['id']}/github", json=repo)
    assert res.status_code == 409 and "already pushes" in res.json()["error"]["message"]


async def test_a_push_that_github_garbles_never_fails_publish(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession, web: FakeWeb, gh: FakeGithub
) -> None:
    """L4: an odd 2xx from GitHub is recorded as a failed push, never a 500 after publishing."""
    sid = await cafe(db_client)
    await connect(db)
    repo = {"repo": "asha-gh/chai-point-site", "push_on_publish": True}
    assert (await db_client.post(f"/sites/{sid}/github", json=repo)).status_code == 200
    gh.broken = True
    res = await db_client.post(f"/sites/{sid}/publish", json={"slug": "chai-point", "seo": SEO})
    assert res.status_code == 200, res.text
    assert res.json()["github"]["ok"] is False


async def test_oauth_callback_edges(
    db_client: AsyncClient, seeded: AsyncSession, db: AsyncSession, gh: FakeGithub
) -> None:
    """L6: a session that ran out during consent goes to sign-in; GitHub's HTML error page is an
    error redirect, not a 500."""
    sid = await cafe(db_client)
    res = await db_client.get(f"/auth/github?site_id={sid}")
    state = httpx.URL(res.headers["location"]).params["state"]
    gh.token_reply = httpx.Response(200, content=b"<html>oops</html>")
    res = await db_client.get("/auth/github/callback", params={"code": "abc", "state": state})
    assert res.status_code == 302 and "github=error" in res.headers["location"]

    res = await db_client.get(f"/auth/github?site_id={sid}")
    db_client.cookies.delete("pc_session")
    res = await db_client.get("/auth/github/callback", params={"code": "abc", "state": "x"})
    assert res.status_code == 302
    assert res.headers["location"].startswith(f"{WEB}/sign-in?next=")
