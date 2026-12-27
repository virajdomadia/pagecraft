"""No-auth routes: `/health`, the published content web renders (`/public/sites/{slug}`), what
published pages send back (contact-form messages, view beacons) and uploaded images in the
no-Blob fallback (`/media/{id}`)."""

import re
import uuid

from fastapi import APIRouter, BackgroundTasks, Request, Response
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.deps import AppSettings, Db
from app.errors import ApiError
from app.models import Publication, Site, SiteMember, Upload, User
from app.schemas.models import Health, HostOut, PublishedSite, SeoIn, SiteContentModel, SubmissionIn
from app.services import billing, domains, limits, visitors
from app.services.export import without_styles
from app.services.sites import DEMO_TTL

router = APIRouter(tags=["public"])

PUBLIC_CACHE = "public, s-maxage=60, stale-while-revalidate=300"
MEDIA_RE = re.compile(r"^([0-9a-f-]{36})(?:\.(?:jpg|png))?$")


@router.get("/health", response_model=Health)
async def health(settings: AppSettings) -> Health:
    return Health(
        ok=True,
        service="pagecraft-api",
        version="1.0.0",
        billing=billing.enabled(settings),
        domains=domains.enabled(settings),
    )


async def live_site(db: AsyncSession, slug: str) -> tuple[Site, Publication, str, bool] | None:
    """The published site at `slug`: (site, its live publication, owner's plan, made in a
    demo sandbox), or None while it isn't published."""
    creator = aliased(User)
    row = (
        await db.execute(
            select(Site, Publication, User.plan, creator.demo)
            .join(Publication, Publication.site_id == Site.id)
            .join(
                SiteMember,
                (SiteMember.site_id == Site.id) & (SiteMember.role == "owner"),
                isouter=True,
            )
            .join(User, User.id == SiteMember.user_id, isouter=True)
            .join(creator, creator.id == Site.created_by, isouter=True)
            .where(
                Site.slug == slug.lower(),
                # A demo sandbox's pages go dark with it, even before the sweep deletes them.
                or_(creator.demo.is_not(True), Site.created_at > func.now() - DEMO_TTL),
                Site.published_at.is_not(None),
                Publication.version == Site.published_version,
            )
        )
    ).first()
    return None if row is None else (row[0], row[1], row[2], bool(row[3]))


NOT_PUBLISHED = "This site is not published"


@router.get("/public/sites/{slug}", response_model=PublishedSite)
async def published_site(slug: str, response: Response, db: Db) -> PublishedSite:
    found = await live_site(db, slug)
    if found is None:
        raise ApiError("not_published", NOT_PUBLISHED, status=404)
    site, pub, plan, demo = found
    response.headers["Cache-Control"] = PUBLIC_CACHE
    return PublishedSite(
        slug=site.slug,
        version=pub.version,
        content=SiteContentModel(**without_styles(pub.content)),
        seo=SeoIn(**pub.seo),
        plan="pro" if plan == "pro" else "free",
        template=site.template,
        demo=demo,
        published_at=site.published_at,  # type: ignore[arg-type]
        custom_domain=site.custom_domain if site.domain_status == "live" else None,
    )


@router.get("/public/hosts/{host}", response_model=HostOut)
async def host_site(host: str, response: Response, db: Db) -> HostOut:
    """D2: web's middleware sends any host that isn't Pagecraft's own here. Unknown hosts get a
    200 with no slug. Never cached at our edge (M5): web caches it under `host:{host}`, which
    the API drops on every change, so a removal takes effect at once."""
    response.headers["Cache-Control"] = "no-store"
    return HostOut(slug=await domains.resolve(db, host))


@router.post("/public/sites/{slug}/submissions", status_code=204)
async def submit_message(
    slug: str,
    body: SubmissionIn,
    request: Request,
    db: Db,
    settings: AppSettings,
    later: BackgroundTasks,
) -> Response:
    """A2: the contact form. Lands in the site's inbox; the owner is emailed only when email
    is on. A filled honeypot gets the same thanks and is dropped."""
    ip = limits.client_ip(request)
    await limits.hit(
        db,
        f"submit:{ip}",
        5,
        limits.MINUTE,
        "That's a few messages in a row. Wait a minute and try again",
    )
    found = await live_site(db, slug)
    if found is None or not visitors.has_form(found[1].content):
        raise ApiError("not_found", "This page doesn't take messages")
    if body.website.strip():
        return Response(status_code=204)
    data = {"name": body.name, "email": body.email, "message": body.message}
    owner = await visitors.submit(db, found[0], data, ip)
    if owner and await visitors.may_mail_owner(db, settings, owner):
        later.add_task(visitors.mail_owner, settings, found[0].name, owner, data)
    return Response(status_code=204)


@router.post("/public/sites/{slug}/views", status_code=204)
async def count_view(slug: str, request: Request, db: Db, settings: AppSettings) -> Response:
    """A3: the published page's beacon; one visitor counts once per day."""
    found = await live_site(db, slug)
    if found is None:
        raise ApiError("not_found", NOT_PUBLISHED)
    agent = request.headers.get("user-agent", "")[:300]
    await visitors.view(db, settings, found[0].id, limits.client_ip(request), agent)
    return Response(status_code=204)


@router.get("/media/{name}", include_in_schema=False)
async def media(name: str, db: Db) -> Response:
    match = MEDIA_RE.match(name)
    if match is None:
        raise ApiError("not_found", "Not found")
    row = await db.get(Upload, uuid.UUID(match.group(1)))
    if row is None:
        raise ApiError("not_found", "Not found")
    return Response(
        content=row.data,
        media_type=row.content_type,
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
