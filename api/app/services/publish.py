"""Publish (04 §6): compact → pycrdt export → validation → `publications` v(n) → revalidate.

The published page is a pure function of the CRDT: `publications.content` is what pycrdt exports
from the compacted document, as validated and normalised (tested), never anything the browser
sent.
"""

import datetime as dt
import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import ApiError
from app.models import Publication, Site
from app.sections import PROPS, ContentError, Seo, validate_content
from app.services import crdt, documents, history, slugs
from app.services.documents import compact_locked, lock_site
from app.services.revalidate import revalidate, site_tag


def site_path(slug: str) -> str:
    return f"/s/{slug}"


def site_url(slug: str, settings: Settings) -> str:
    """The address a person shares. `/s/{slug}` on web is the one that works everywhere; the
    `{slug}.{site_host}` subdomain works once wildcard DNS exists (PRD resolved questions)."""
    return settings.web_url.rstrip("/") + site_path(slug)


async def slug_taken(db: AsyncSession, slug: str, exclude: uuid.UUID | None = None) -> bool:
    query = select(func.count()).select_from(Site).where(Site.slug == slug)
    if exclude is not None:
        query = query.where(Site.id != exclude)
    return bool((await db.execute(query)).scalar_one())


async def check_slug(db: AsyncSession, slug: str, exclude: uuid.UUID | None = None) -> None:
    """422 `reserved_slug` / `invalid_slug`, 409 `slug_taken` with a suggestion."""
    issue = slugs.problem(slug)
    if issue is not None:
        raise ApiError(issue[0], issue[1], status=422)
    if await slug_taken(db, slug, exclude):
        suggestion = await slugs.suggest(slug, lambda s: slug_taken(db, s, exclude))
        raise ApiError(
            "slug_taken",
            f"{slug} is taken — try {suggestion}",
            status=409,
            details={"suggestion": suggestion},
        )


def validate_seo(seo: dict[str, Any]) -> dict[str, Any]:
    try:
        return Seo.model_validate(seo).model_dump()
    except ValidationError as exc:
        err = exc.errors()[0]
        field = ".".join(str(p) for p in err["loc"])
        raise ApiError(
            "validation",
            str(err["msg"]).removeprefix("Value error, "),
            details={"fields": {f"seo.{field}": str(err["msg"])}},
        ) from exc


async def publish_site(
    db: AsyncSession,
    site_id: uuid.UUID,
    *,
    slug: str,
    seo: dict[str, Any],
    user_id: uuid.UUID | None,
    settings: Settings,
) -> Publication:
    slug = slug.strip().lower()
    await check_slug(db, slug, exclude=site_id)
    seo = validate_seo(seo)

    site = await lock_site(db, site_id)
    await compact_locked(db, site)
    draft = content = crdt.export(crdt.load(site.snapshot))
    try:
        content = validate_content(content)
    except ContentError as exc:
        raise ApiError(
            "invalid_content",
            exc.message,
            status=422,
            details={"section_id": exc.section_id, "field": exc.field},
        ) from exc

    old_slug = site.slug if site.published_at else None
    site.published_version += 1
    publication = Publication(
        site_id=site.id,
        version=site.published_version,
        slug=slug,
        content=content,
        seo=seo,
        published_by=user_id,
    )
    db.add(publication)
    await history.take(db, site.id, draft, f"Published v{site.published_version}", user_id)
    site.slug = slug
    site.published_at = dt.datetime.now(dt.UTC)
    await db.commit()

    tags = {site_tag(slug)}
    if old_slug and old_slug != slug:
        tags.add(site_tag(old_slug))
    await revalidate(sorted(tags), settings)
    return publication


def _same(section: dict[str, Any]) -> tuple[Any, ...]:
    """What a reader would see: props normalised as publish does, so defaults aren't a change."""
    props = section.get("props")
    try:
        props = PROPS[section["type"]].model_validate(props).model_dump()
    except (KeyError, ValidationError):
        pass  # mid-edit / invalid: compared raw (publish would refuse it anyway)
    return section.get("type"), section.get("variant"), props


def section_diff(old: dict[str, Any], new: dict[str, Any]) -> tuple[list[dict[str, str]], bool]:
    """Per section: added / edited / removed (draft order, then removed ones). The bool is
    "the site name, theme or section order changed", which changes the page but no section."""
    before = {s["id"]: s for s in old["sections"]}
    now = {s["id"]: s for s in new["sections"]}
    changed = [
        {"section_id": i, "type": s["type"], "change": "added" if i not in before else "edited"}
        for i, s in now.items()
        if i not in before or _same(s) != _same(before[i])
    ] + [
        {"section_id": i, "type": s["type"], "change": "removed"}
        for i, s in before.items()
        if i not in now
    ]
    kept = [i for i in now if i in before]
    site_changed = (
        [i for i in before if i in now] != kept
        or old["site"].get("name") != new["site"].get("name")
        or old["site"].get("theme") != new["site"].get("theme")
    )
    return changed, site_changed


async def publish_diff(
    db: AsyncSession, site: Site
) -> tuple[int | None, list[dict[str, str]], bool]:
    """The draft against the last publication (L6). Never published: nothing to compare."""
    last = (
        await db.execute(
            select(Publication)
            .where(Publication.site_id == site.id)
            .order_by(Publication.version.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if last is None:
        return None, [], False
    # shortcut: read without the row lock, like GET /doc; a compaction landing mid-read can
    # show a stale list until the dialog is reopened. Lock it if that is ever seen.
    draft = await documents.current_content(db, site)
    return last.version, *section_diff(last.content, draft)


async def unpublish_site(db: AsyncSession, site: Site, settings: Settings) -> None:
    was = site.slug if site.published_at else None
    site.published_at = None
    await db.commit()
    if was:
        await revalidate([site_tag(was)], settings)
