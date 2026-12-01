"""Sites: create from a template (R2), the dashboard cards (R1), settings (R6)."""

import datetime as dt
import secrets
import uuid
from typing import Any

from pycrdt import Array, Map
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.deps import Access
from app.errors import ApiError
from app.models import Comment, Publication, Site, SiteMember, Template, User
from app.schemas.models import Member, SeoIn, SiteCard, SiteContentModel, SiteDetail
from app.services import crdt, documents, uploads, visitors
from app.services.publish import check_slug, site_url, slug_taken
from app.services.slugs import slugify, suggest

FREE_SITE_LIMIT = 3
PRO_SITE_LIMIT = 20
PREVIEW_TYPES = ("nav", "hero")


def site_limit(user: User) -> int:
    return PRO_SITE_LIMIT if user.plan == "pro" else FREE_SITE_LIMIT


async def owned_count(db: AsyncSession, user: User) -> int:
    return (
        await db.execute(
            select(func.count())
            .select_from(SiteMember)
            .where(SiteMember.user_id == user.id, SiteMember.role == "owner")
        )
    ).scalar_one()


def rename_in_doc(name: str, old_name: str | None = None) -> Any:
    """Server-side edit used on create: the site's name, its SEO title and every nav / footer
    brand that still carries the template's name become the new name."""

    def edit(site: Map, sections: Array) -> None:
        crdt.set_text(site, "name", name)
        seo = site.get("seo")
        if isinstance(seo, Map):
            crdt.set_text(seo, "title", name)
        for section in sections:
            props = section.get("props") if isinstance(section, Map) else None
            if isinstance(props, Map) and "brand" in props:
                if old_name is None or str(props["brand"]).lower() == old_name.lower():
                    crdt.set_text(props, "brand", name)

    return edit


async def _within_limit(db: AsyncSession, user: User) -> None:
    if await owned_count(db, user) >= site_limit(user):
        limit = site_limit(user)
        plan = "Pro" if user.plan == "pro" else "free"
        raise ApiError(
            "plan_limit",
            f"The {plan} plan includes {limit} sites. Delete one to make another",
            status=402,
            details={"limit": limit},
        )


async def can_create(db: AsyncSession, user: User, template_key: str, slug: str) -> Template:
    """Every check `create_site` makes, so an import runs them before it stores an image (M3)."""
    tpl = await db.get(Template, template_key)
    if tpl is None:
        raise ApiError("validation", "Unknown template", details={"fields": {"template": "?"}})
    if tpl.premium and user.plan != "pro":
        raise ApiError("premium_template", "That template is part of Pro", status=402)
    if not user.demo:
        await check_slug(db, slug)
    await _within_limit(db, user)
    return tpl


async def create_site(
    db: AsyncSession,
    user: User,
    *,
    name: str,
    template_key: str,
    slug: str | None,
    content: dict[str, Any] | None = None,
    site_id: uuid.UUID | None = None,
    rename: bool = True,
) -> Site:
    """From the template, or from `content` (a duplicate's current page, A6; an import, D4,
    keeps it exactly: `rename=False`)."""
    name = name.strip()
    wanted = (slug or slugify(name)).strip().lower()
    if user.demo:  # a visitor's sandbox never claims a real-looking address (H1)
        wanted = f"demo-{secrets.token_hex(4)}"
    tpl = await can_create(db, user, template_key, wanted)
    # Serialise one user's creates, so parallel requests can't each pass the limit (L1).
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())
    await _within_limit(db, user)

    base = tpl.snapshot if content is None else crdt.build_update(content)
    old_name = crdt.export(crdt.load(base))["site"].get("name")
    edit = crdt.server_edit(base, [], rename_in_doc(name, old_name)) if rename else None
    snapshot = crdt.compact(base, [edit] if edit else [])
    site = Site(name=name, template=tpl.key, slug=wanted, snapshot=snapshot, created_by=user.id)
    if site_id is not None:
        site.id = site_id
    db.add(site)
    await db.flush()
    db.add(SiteMember(site_id=site.id, user_id=user.id, role="owner"))
    await db.commit()
    return site


def _preview(content: dict[str, Any]) -> SiteContentModel:
    picked = [s for s in content.get("sections", []) if s.get("type") in PREVIEW_TYPES][:2]
    return SiteContentModel(site=content.get("site", {}), sections=picked)


def card(
    site: Site,
    role: str,
    content: dict[str, Any],
    settings: Settings,
    user: User,
    *,
    unread: int = 0,
    views: list[int] | None = None,
) -> SiteCard:
    published = site.published_at is not None
    return SiteCard(
        id=site.id,
        name=site.name,
        template=site.template,
        slug=site.slug,
        status="published" if published else "draft",
        published_url=site_url(site.slug, settings) if published else None,
        published_version=site.published_version,
        updated_at=site.updated_at,
        role=role,  # type: ignore[arg-type]
        protected=user.demo,
        preview=_preview(content),
        unread=unread,
        views=views if views is not None else [0] * visitors.WINDOW,
    )


async def list_cards(db: AsyncSession, user: User, settings: Settings) -> list[SiteCard]:
    rows = (
        await db.execute(
            select(Site, SiteMember.role)
            .join(SiteMember, SiteMember.site_id == Site.id)
            .where(SiteMember.user_id == user.id)
            .order_by(Site.updated_at.desc())
        )
    ).all()
    numbers = await visitors.stats(db, [site.id for site, _ in rows])
    cards = []
    for site, role in rows:
        content = await documents.current_content(db, site)
        unread, views = numbers[site.id]
        cards.append(card(site, role, content, settings, user, unread=unread, views=views))
    return cards


async def detail(db: AsyncSession, access: Access, settings: Settings) -> SiteDetail:
    site = access.site
    content = await documents.current_content(db, site)
    members = (
        await db.execute(
            select(User, SiteMember.role)
            .join(SiteMember, SiteMember.user_id == User.id)
            .where(SiteMember.site_id == site.id)
            .order_by(SiteMember.created_at)
        )
    ).all()
    base = card(site, access.role, content, settings, access.user)
    seo = content.get("site", {}).get("seo", {})
    return SiteDetail(
        **base.model_dump(),
        # Clipped: a draft may be over a limit (publish refuses it); the response model may not.
        seo=SeoIn(
            title=seo.get("title", "")[:70],
            description=seo.get("description", "")[:160],
            og_image=seo.get("og_image", "")[:300],
        ),
        members=[
            Member.model_validate(
                {
                    "id": u.id,
                    "name": u.name,
                    "email": u.email,
                    "role": r,
                    "avatar_colour": u.avatar_colour,
                }
            )
            for u, r in members
        ],
        published_at=site.published_at,
        site_host=settings.site_host,
        ai_copy=bool(settings.gemini_api_key),  # unset or blank: off
    )


async def slug_suggestion(db: AsyncSession, slug: str, exclude: uuid.UUID | None) -> str:
    return await suggest(slug, lambda s: slug_taken(db, s, exclude))


async def delete_site(db: AsyncSession, site: Site, settings: Settings) -> None:
    """Database first, then best-effort Blob cleanup: a failed cleanup leaves orphan images,
    never a live site with broken ones (L5)."""
    await db.execute(delete(Publication).where(Publication.site_id == site.id))
    await db.delete(site)
    await db.commit()
    await uploads.delete_prefix(site.id, settings)


# --- the landing page's demo (H1) ---------------------------------------------------------------

DEMO_TTL = dt.timedelta(hours=24)
DEMO_DOMAIN = "@demo.pagecraft.app"
DEMO_PEOPLE = {"creator": ("Deepa Nair", "#2EC4B6"), "collaborator": ("Rohan Mehta", "#FF6B6B")}


async def open_demo(db: AsyncSession, persona: str, settings: Settings) -> User:
    """Each click is a private sandbox: a fresh Deepa (owner) + Rohan (editor) and their own
    copy of Kaapi Corner. Visitors never share a site, never see the public showcase, and
    everything they make is gone after `DEMO_TTL`."""
    await sweep_demo(db, settings)
    tag = secrets.token_hex(4)
    people = {
        key: User(email=f"{key}-{tag}{DEMO_DOMAIN}", name=name, avatar_colour=colour, demo=True)
        for key, (name, colour) in DEMO_PEOPLE.items()
    }
    db.add_all(people.values())
    await db.flush()
    site = await create_site(
        db, people["creator"], name="Kaapi Corner", template_key="cafe", slug=None
    )
    db.add(SiteMember(site_id=site.id, user_id=people["collaborator"].id, role="editor"))
    db.add_all(visitors.demo_extras(site.id))
    db.add_all(demo_thread(site.id, people["collaborator"].id, people["creator"].id))
    await db.commit()
    return people[persona]


def demo_thread(site_id: uuid.UUID, rohan: uuid.UUID, deepa: uuid.UUID) -> list[Comment]:
    """A short review thread on the sandbox's hero, so comments show on first look (A5)."""
    now = dt.datetime.now(dt.UTC)
    said = [
        (rohan, "s_hero01", "Can we mention we open at 7? Office crowd keeps asking.", 26),
        (deepa, "s_hero01", "Good call. I'll add it to the eyebrow line.", 25),
        (rohan, "s_menu01", "Cold coffee tonic is ₹180 now, not ₹160. Fixed it here.", 4),
    ]
    return [
        Comment(
            site_id=site_id,
            section_id=section,
            author_id=who,
            body=body,
            created_at=now - dt.timedelta(hours=hours),
            resolved_at=now - dt.timedelta(hours=3) if hours == 4 else None,
        )
        for who, section, body, hours in said
    ]


async def demo_teammate(db: AsyncSession, user: User) -> User:
    """The other half of `user`'s sandbox (Deepa ↔ Rohan): "open as your teammate" (L3).
    Only ever a demo user of the same sandbox, so it can't reach anyone else's data."""
    persona, _, rest = user.email.partition("-")
    other = {"creator": "collaborator", "collaborator": "creator"}.get(persona)
    if not user.demo or not user.email.endswith(DEMO_DOMAIN) or other is None:
        raise ApiError("forbidden", "Only the demo has a teammate to open")
    partner = (
        await db.execute(select(User).where(User.email == f"{other}-{rest}", User.demo))
    ).scalar_one_or_none()
    if partner is None:
        raise ApiError("not_found", "This demo has expired. Start a new one from the home page")
    return partner


async def sweep_demo(db: AsyncSession, settings: Settings) -> None:
    expired = select(User.id).where(
        User.demo, User.email.endswith(DEMO_DOMAIN), User.created_at < func.now() - DEMO_TTL
    )
    for site in (await db.execute(select(Site).where(Site.created_by.in_(expired)))).scalars():
        await delete_site(db, site, settings)
    await db.execute(delete(User).where(User.id.in_(expired)))
    await db.commit()
