"""GitHub push (R4-3, 04 §12b): the export's files committed to a repo in the owner's account.

One commit per push through the Git Data API, no clone: blobs → one tree (the repo becomes
exactly the export) → one commit on the branch head → move the branch. Tokens (OAuth app,
scope `public_repo`: the repos it makes are public) are AES-GCM encrypted at rest with a key
derived from GITHUB_CLIENT_SECRET.
A failed push is recorded on the site and never blocks Publish; a refused token deletes the
connection and turns push-on-publish off.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import os
import re
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import ApiError
from app.models import GithubConnection, Site, SiteMember
from app.services import export

# httpx and cryptography load on first use (see app/services/revalidate.py): only the GitHub
# export needs them.
if TYPE_CHECKING:
    import httpx
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests swap in a mock
API = "https://api.github.com"
OAUTH = "https://github.com/login/oauth"
TIMEOUT = 20.0
REPO = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$")
REFUSED = "GitHub refused the saved sign-in. Reconnect GitHub to push again"
SCOPE = "public_repo"
STARTER = {"README.md", ".gitignore", "LICENSE"}  # what GitHub's auto_init can leave


class GithubError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def enabled(settings: Settings) -> bool:
    return bool(settings.github_client_id and settings.github_client_secret)


def callback_url(settings: Settings) -> str:
    return settings.web_url.rstrip("/") + "/api/auth/github/callback"


def _aes(settings: Settings) -> AESGCM:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    assert settings.github_client_secret is not None
    secret = settings.github_client_secret.get_secret_value().encode()
    return AESGCM(hashlib.sha256(b"pagecraft github token v1:" + secret).digest())


def encrypt(settings: Settings, token: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + _aes(settings).encrypt(nonce, token.encode(), b"github")


def decrypt(settings: Settings, blob: bytes) -> str | None:
    """None when the key changed (secret rotated): the user reconnects."""
    from cryptography.exceptions import InvalidTag

    try:
        return _aes(settings).decrypt(blob[:12], blob[12:], b"github").decode()
    except (InvalidTag, ValueError):
        return None


def valid_repo(repo: str) -> bool:
    return bool(REPO.match(repo)) and ".." not in repo


async def save_connection(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID, login: str, token: str
) -> None:
    values = {"user_id": user_id, "login": login, "token_enc": encrypt(settings, token)}
    await db.execute(
        insert(GithubConnection)
        .values(**values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await db.commit()


async def disconnect(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Deletes the token; the user's sites stop pushing on publish."""
    await db.execute(delete(GithubConnection).where(GithubConnection.user_id == user_id))
    owned = select(SiteMember.site_id).where(
        SiteMember.user_id == user_id, SiteMember.role == "owner"
    )
    await db.execute(update(Site).where(Site.id.in_(owned)).values(github_push=False))
    await db.commit()


async def connection(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> tuple[str, str] | None:
    """(login, token) of the user's connection, if any (and readable)."""
    row = await db.get(GithubConnection, user_id)
    if row is None or not enabled(settings):
        return None
    token = decrypt(settings, row.token_enc)
    return (row.login, token) if token else None


def client() -> httpx.AsyncClient:
    import httpx

    return httpx.AsyncClient(transport=TRANSPORT, timeout=TIMEOUT)


async def call(
    http: httpx.AsyncClient, token: str, method: str, path: str, body: Any = None
) -> Any:
    import httpx

    try:
        res = await http.request(
            method,
            API + path,
            json=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "pagecraft",
            },
        )
    except httpx.HTTPError as exc:
        raise GithubError(0, "GitHub didn't answer. Try again in a minute") from exc
    if res.status_code >= 400:
        try:
            message = str(res.json().get("message", ""))[:200]
        except ValueError:
            message = ""
        raise GithubError(res.status_code, message or f"GitHub answered {res.status_code}")
    return res.json() if res.content else None


async def exchange(settings: Settings, code: str) -> tuple[str, str]:
    """OAuth callback: code → (login, token)."""
    assert settings.github_client_secret is not None
    async with client() as http:
        res = await http.post(
            f"{OAUTH}/access_token",
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret.get_secret_value(),
                "code": code,
                "redirect_uri": callback_url(settings),
            },
            headers={"Accept": "application/json"},
        )
        try:
            token = res.json().get("access_token") if res.is_success else None
        except (ValueError, AttributeError):  # GitHub's HTML error page (L6)
            token = None
        if not isinstance(token, str) or not token:
            raise GithubError(res.status_code, "GitHub didn't confirm the sign-in")
        user = await call(http, token, "GET", "/user")
    return str(user["login"]), token


async def revoke(settings: Settings, token: str) -> None:
    """L1: Disconnect also ends the grant on GitHub's side. Best effort: the row goes anyway."""
    import httpx

    assert settings.github_client_secret is not None
    async with client() as http:
        try:
            await http.request(
                "DELETE",
                f"{API}/applications/{settings.github_client_id}/grant",
                json={"access_token": token},
                auth=(
                    settings.github_client_id or "",
                    settings.github_client_secret.get_secret_value(),
                ),
                headers={"Accept": "application/vnd.github+json", "User-Agent": "pagecraft"},
            )
        except httpx.HTTPError:
            pass


async def repos(token: str) -> list[str]:
    async with client() as http:
        query = "per_page=100&sort=pushed&affiliation=owner"
        rows = await call(http, token, "GET", f"/user/repos?{query}")
    return [str(r["full_name"]) for r in rows][:100]


async def ensure_repo(token: str, login: str, repo: str, homepage: str, replace: bool) -> None:
    """The repo must accept a push; `login/<new name>` is created (with a first commit, since
    the Git Data API can't write to an empty repo). A push makes the repo exactly the export,
    so one holding anything but an earlier export or GitHub's starter files needs `replace`
    (M6): 409."""
    async with client() as http:
        try:
            info = await call(http, token, "GET", f"/repos/{repo}")
        except GithubError as exc:
            owner, _, name = repo.partition("/")
            if exc.status != 404 or owner.lower() != login.lower():
                raise
            await call(
                http,
                token,
                "POST",
                "/user/repos",
                {
                    "name": name,
                    "auto_init": True,
                    "description": "My website, exported from Pagecraft",
                    "homepage": homepage,
                },
            )
            return
        if not info.get("permissions", {}).get("push"):
            raise GithubError(403, "You can't push to that repo")
        try:
            root = await call(http, token, "GET", f"/repos/{repo}/contents/")
        except GithubError as exc:
            if exc.status != 404:  # 404: an empty repo
                raise
            root = []
    names = {str(f.get("name")) for f in root if isinstance(f, dict)}
    if not replace and "pagecraft.json" not in names and not names <= STARTER:
        raise GithubError(
            409, f"Pushing replaces everything in {repo} with your site. Pick a new repo instead?"
        )


async def push(token: str, repo: str, files: dict[str, bytes], message: str) -> dict[str, Any]:
    async with client() as http:
        info = await call(http, token, "GET", f"/repos/{repo}")
        branch = info["default_branch"]
        head = await call(http, token, "GET", f"/repos/{repo}/git/ref/heads/{branch}")
        tree = []
        for path in sorted(files):
            blob = await call(
                http,
                token,
                "POST",
                f"/repos/{repo}/git/blobs",
                {"content": base64.b64encode(files[path]).decode(), "encoding": "base64"},
            )
            tree.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        made = await call(http, token, "POST", f"/repos/{repo}/git/trees", {"tree": tree})
        commit = await call(
            http,
            token,
            "POST",
            f"/repos/{repo}/git/commits",
            {"message": message, "tree": made["sha"], "parents": [head["object"]["sha"]]},
        )
        await call(
            http,
            token,
            "PATCH",
            f"/repos/{repo}/git/refs/heads/{branch}",
            {"sha": commit["sha"], "force": False},
        )
    return commit


async def owner_id(db: AsyncSession, site_id: uuid.UUID) -> uuid.UUID | None:
    return (
        await db.execute(
            select(SiteMember.user_id).where(
                SiteMember.site_id == site_id, SiteMember.role == "owner"
            )
        )
    ).scalar_one_or_none()


async def push_site(db: AsyncSession, site: Site, settings: Settings) -> dict[str, Any]:
    """Push the site's export to its repo with the owner's token → the recorded result."""
    last: dict[str, Any] = {
        "at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "ok": False,
        "version": site.published_version or None,
        "url": None,
    }
    owner = await owner_id(db, site.id)
    conn = await connection(db, settings, owner) if owner else None
    if conn is None or not site.github_repo:
        last["message"] = REFUSED
        site.github_push = False
    else:
        try:
            files, version, seo, _ = await export.files(db, site, settings)
            title = seo.get("title") or site.name
            commit = await push(conn[1], site.github_repo, files, f"Publish v{version}: {title}")
            last |= {
                "ok": True,
                "version": version,
                "url": commit.get("html_url"),
                "message": f"Pushed v{version} to {site.github_repo}",
            }
        except ApiError as exc:
            last["message"] = exc.message
        except (ValueError, KeyError, TypeError) as exc:  # an odd 2xx: Publish already happened
            last["message"] = f"GitHub answered something unexpected ({type(exc).__name__})"
        except GithubError as exc:
            if exc.status == 401:
                await db.execute(delete(GithubConnection).where(GithubConnection.user_id == owner))
                site.github_push = False
                last["message"] = REFUSED
            else:
                last["message"] = f"GitHub said: {exc.message}"
    site.github_last = last
    await db.commit()
    return last
