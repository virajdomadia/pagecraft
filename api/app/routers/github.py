"""GitHub push (D3, 06 §C): connect (OAuth, scope `public_repo`), pick a repo, push now or on
publish.
Every route answers 503 until GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET are set; the status
route says `available: false` instead, so Settings hides "Connect GitHub"."""

import hmac
import secrets
import uuid
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select

from app.config import Settings
from app.deps import Access, AppSettings, CurrentUser, Db, Owner, current_user, load_access
from app.errors import ApiError
from app.models import Site, User
from app.schemas.models import GithubIn, GithubLast, GithubStatus
from app.services import github, limits
from app.services.auth import _secure
from app.services.publish import site_url

router = APIRouter(tags=["github"])

STATE_COOKIE = "pc_gh_state"
OFF = "GitHub isn't switched on for this Pagecraft"


def _require(settings: Settings) -> None:
    if not github.enabled(settings):
        raise ApiError("unavailable", OFF)


async def _status(db: Db, access: Access, settings: Settings) -> GithubStatus:
    site = access.site
    conn = await github.connection(db, settings, access.user.id)
    repos: list[str] = []
    if conn is not None:
        try:
            repos = await github.repos(conn[1])
        except github.GithubError as exc:
            if exc.status == 401:  # revoked on GitHub's side: forget it
                await github.disconnect(db, access.user.id)
                conn = None
    return GithubStatus(
        available=github.enabled(settings),
        login=conn[0] if conn else None,
        repo=site.github_repo,
        push_on_publish=site.github_push,
        last=GithubLast.model_validate(site.github_last) if site.github_last else None,
        repos=repos,
        suggestion=f"{conn[0]}/{site.slug}-site" if conn else None,
    )


@router.get("/auth/github")
async def github_connect(
    site_id: uuid.UUID, db: Db, user: CurrentUser, settings: AppSettings
) -> RedirectResponse:
    """→ GitHub's consent page; back on the site's Settings → Export afterwards."""
    _require(settings)
    await load_access(db, site_id, user)
    await limits.hit(db, f"github-connect:{user.id}", 20, limits.HOUR)
    state = secrets.token_urlsafe(24)
    query = urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": github.callback_url(settings),
            "scope": github.SCOPE,
            "state": state,
        }
    )
    res = RedirectResponse(f"{github.OAUTH}/authorize?{query}", status_code=302)
    res.set_cookie(
        STATE_COOKIE,
        f"{state}.{site_id}",
        max_age=600,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_secure(settings),
    )
    return res


@router.get("/auth/github/callback")
async def github_callback(
    request: Request,
    db: Db,
    user: Annotated[User | None, Depends(current_user)],
    settings: AppSettings,
    code: str = "",
    state: str = "",
) -> RedirectResponse:
    _require(settings)
    saved, _, site = request.cookies.get(STATE_COOKIE, "").partition(".")
    try:
        back = f"/sites/{uuid.UUID(site)}/settings"
    except ValueError:
        back = "/sites"
    web = settings.web_url.rstrip("/")
    if user is None:  # the session ran out during consent (L6): sign in, then connect again
        return RedirectResponse(f"{web}/sign-in?next={back}%23export", status_code=302)
    outcome = "error"
    if saved and code and hmac.compare_digest(saved, state):
        try:
            login, token = await github.exchange(settings, code)
            await github.save_connection(db, settings, user.id, login, token)
            outcome = "connected"
        except github.GithubError:
            pass
    res = RedirectResponse(f"{web}{back}?github={outcome}#export", status_code=302)
    res.delete_cookie(STATE_COOKIE, path="/")
    return res


@router.delete("/auth/github", status_code=204)
async def github_disconnect(db: Db, user: CurrentUser, settings: AppSettings) -> Response:
    conn = await github.connection(db, settings, user.id)
    if conn is not None:
        await github.revoke(settings, conn[1])
    await github.disconnect(db, user.id)
    return Response(status_code=204)


@router.get("/sites/{site_id}/github", response_model=GithubStatus)
async def github_status(access: Owner, db: Db, settings: AppSettings) -> GithubStatus:
    return await _status(db, access, settings)


@router.post("/sites/{site_id}/github", response_model=GithubStatus)
async def github_settings(
    body: GithubIn, access: Owner, db: Db, settings: AppSettings
) -> GithubStatus:
    """Choose the repo (`login/<new name>` is created) and whether every publish pushes."""
    _require(settings)
    site = access.site
    if body.repo:
        repo = body.repo.strip()
        if not github.valid_repo(repo):
            raise ApiError("validation", "Pick a repo as owner/name")
        conn = await github.connection(db, settings, access.user.id)
        if conn is None:
            raise ApiError("forbidden", "Connect GitHub first")
        shared = await db.execute(
            select(func.count())
            .select_from(Site)
            .where(func.lower(Site.github_repo) == repo.lower(), Site.id != site.id)
        )
        if shared.scalar_one():  # M6: two sites would overwrite each other on alternate publishes
            raise ApiError("conflict", "Another Pagecraft site already pushes to that repo")
        await limits.hit(db, f"github-repo:{access.user.id}", 20, limits.HOUR)
        try:
            await github.ensure_repo(
                conn[1], conn[0], repo, site_url(site.slug, settings), body.replace
            )
        except github.GithubError as exc:
            if exc.status == 409:
                raise ApiError("repo_not_empty", exc.message, status=409) from exc
            raise ApiError("validation", f"GitHub said: {exc.message}") from exc
        site.github_repo = repo
    else:
        site.github_repo = None
    site.github_push = bool(site.github_repo) and body.push_on_publish
    await db.commit()
    return await _status(db, access, settings)


@router.post("/sites/{site_id}/github/push", response_model=GithubStatus)
async def github_push(access: Owner, db: Db, settings: AppSettings) -> GithubStatus:
    _require(settings)
    if not access.site.github_repo:
        raise ApiError("validation", "Pick a repo first")
    await limits.hit(db, f"github-push:{access.user.id}", 20, limits.HOUR)
    await github.push_site(db, access.site, settings)
    return await _status(db, access, settings)
