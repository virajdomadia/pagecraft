"""`/templates`, `/sites/*` and `/uploads` (06 §C). Every `/sites/{id}/*` route resolves the
member row first; a non-member gets 404, never a hint that the site exists."""

import asyncio
import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Header, Query, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from pycrdt import Array, Map
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from app.deps import AppSettings, CurrentUser, Db, Member, Owner, load_access, session_token
from app.errors import ApiError
from app.models import TEMPLATE_KEYS, Comment, SiteSnapshot, Template, Upload, User
from app.schemas.models import (
    AwarenessIn,
    CommentAuthor,
    CommentIn,
    CommentOut,
    CreateSite,
    DocOut,
    GithubLast,
    ImportPreview,
    InviteCreated,
    InviteIn,
    InviteOut,
    PatchSite,
    PublishDiff,
    PublishIn,
    PublishOut,
    ReadIn,
    RewriteIn,
    RewriteOut,
    SectionChange,
    SeqOut,
    SiteCard,
    SiteContentModel,
    SiteDetail,
    SitesOut,
    SlugCheck,
    SnapshotContent,
    SnapshotOut,
    SubmissionOut,
    TemplateOut,
    UpdatesIn,
    UploadOut,
)
from app.services import (
    copy_ai,
    crdt,
    documents,
    domains,
    export,
    github,
    history,
    imports,
    invites,
    limits,
    presence,
    publish,
    sites,
    slugs,
    stream,
    uploads,
    visitors,
)
from app.services.auth import hash_token
from app.services.revalidate import revalidate, site_tag

router = APIRouter(tags=["sites"])

MAX_SEQ = 2**63 - 1  # bigint
PROTECTED = "Demo sites keep the address they were given — sign up to choose your own"


@router.get("/templates", response_model=list[TemplateOut])
async def list_templates(db: Db, user: CurrentUser, settings: AppSettings) -> list[TemplateOut]:
    rows = (await db.execute(select(Template).order_by(Template.sort))).scalars()
    return [
        TemplateOut(
            key=t.key,
            name=t.name,
            business=t.business,
            description=t.description,
            premium=t.premium,
            locked=t.premium and user.plan != "pro",
            preview_url=t.preview_url,
            content=SiteContentModel(**crdt.export(crdt.load(t.snapshot))),
        )
        for t in rows
    ]


@router.get("/sites", response_model=SitesOut)
async def list_sites(db: Db, user: CurrentUser, settings: AppSettings) -> SitesOut:
    return SitesOut(
        sites=await sites.list_cards(db, user, settings),
        limit=sites.site_limit(user),
        owned=await sites.owned_count(db, user),
    )


@router.get("/sites/slug-check", response_model=SlugCheck)
async def slug_check(
    slug: str, db: Db, user: CurrentUser, site_id: uuid.UUID | None = None
) -> SlugCheck:
    """Live check for the template picker, the publish dialog and settings (R2)."""
    if site_id is not None:
        await load_access(db, site_id, user)
    slug = slug.strip().lower()
    issue = slugs.problem(slug)
    if issue is not None:
        code, message = issue
        return SlugCheck(
            slug=slug,
            available=False,
            reason="reserved" if code == "reserved_slug" else "invalid",
            message=message,
            suggestion=None,
        )
    if await publish.slug_taken(db, slug, site_id):
        suggestion = await sites.slug_suggestion(db, slug, site_id)
        return SlugCheck(
            slug=slug,
            available=False,
            reason="taken",
            message=f"{slug} is taken",
            suggestion=suggestion,
        )
    return SlugCheck(slug=slug, available=True, reason="ok", message="Available", suggestion=None)


@router.post("/sites", response_model=SiteCard, status_code=201)
async def create_site(
    body: CreateSite, db: Db, user: CurrentUser, settings: AppSettings
) -> SiteCard:
    await limits.hit(db, f"create-site:{user.id}", 20, limits.HOUR)
    site = await sites.create_site(
        db, user, name=body.name, template_key=body.template, slug=body.slug
    )
    content = await documents.current_content(db, site)
    return sites.card(site, "owner", content, settings, user)


@router.post(
    "/sites/import",
    response_model=SiteCard | ImportPreview,
    status_code=201,
    responses={200: {"model": ImportPreview}},
)
async def import_site(
    response: Response,
    db: Db,
    user: CurrentUser,
    settings: AppSettings,
    file: Annotated[UploadFile, File()],
    slug: Annotated[str | None, Form(max_length=40)] = None,
    dry_run: Annotated[bool, Form()] = False,
) -> SiteCard | ImportPreview:
    """D4 (S18): an export zip or its `pagecraft.json` → a new draft site with its own copies
    of the images. `dry_run` only checks it and suggests a free address (200)."""
    await limits.hit(db, f"import:{user.id}", 30, limits.HOUR)
    data = await file.read(imports.MAX_UPLOAD + 1)
    if len(data) > imports.MAX_UPLOAD:
        raise ApiError(
            "file_too_large", "That file is over 4 MB: the limit for an import", status=413
        )
    parsed = await asyncio.to_thread(imports.read, data)
    name = str(parsed.content["site"]["name"]).strip() or "Imported site"
    wanted = (slug or parsed.doc.slug or slugs.slugify(name)).strip().lower()
    template = parsed.doc.template if parsed.doc.template in TEMPLATE_KEYS else "cafe"
    if dry_run:
        free = slugs.problem(wanted) is None and not await publish.slug_taken(db, wanted)
        response.status_code = 200
        return ImportPreview(
            name=name,
            slug=wanted,
            available=free,
            suggestion=None if free else await sites.slug_suggestion(db, wanted, None),
            sections=len(parsed.content["sections"]),
            images=len(parsed.images),
            template=template,
        )

    if slug is None and (slugs.problem(wanted) or await publish.slug_taken(db, wanted)):
        wanted = await sites.slug_suggestion(db, wanted, None)  # no choice made: a free one
    await limits.hit(db, f"create-site:{user.id}", 20, limits.HOUR)
    # M3: everything that can refuse runs before an image is stored, and each image counts
    # against the same per-user bound as an upload.
    await sites.can_create(db, user, template, wanted)
    for _ in parsed.images:
        await limits.hit(db, f"upload:{user.id}", 60, limits.HOUR)
    paths = {u: parsed.doc.images[u] for u in parsed.images}
    images = await asyncio.to_thread(imports.process, parsed.images, paths)
    new_id = uuid.uuid4()
    urls: dict[str, str] = {}
    rows: list[Upload] = []
    try:
        for url, image in images.items():
            if settings.blob_read_write_token is not None:
                urls[url] = await uploads.store(db, new_id, image, settings)
            else:  # Postgres fallback: the rows go in once the site exists (foreign key)
                row = Upload(
                    id=uuid.uuid4(),
                    site_id=new_id,
                    content_type=image.content_type,
                    data=image.data,
                    width=image.width,
                    height=image.height,
                )
                rows.append(row)
                urls[url] = f"/api/media/{row.id}.{image.ext}"
        content = export.rewrite(parsed.content, lambda u: urls.get(u, u))
        site = await sites.create_site(
            db,
            user,
            name=name[:60],
            template_key=template,
            slug=wanted,
            content=content,
            site_id=new_id,
            rename=False,
        )
    except BaseException:  # a race lost after the checks: don't leave the images behind
        await uploads.delete_prefix(new_id, settings)
        raise
    if rows:
        db.add_all(rows)
        await db.commit()
    return sites.card(site, "owner", await documents.current_content(db, site), settings, user)


@router.get("/sites/{site_id}", response_model=SiteDetail)
async def get_site(access: Member, db: Db, settings: AppSettings) -> SiteDetail:
    return await sites.detail(db, access, settings)


@router.get("/sites/{site_id}/doc", response_model=DocOut)
async def get_doc(access: Member, db: Db, since: int | None = None) -> DocOut:
    """Snapshot + tail (04 §4). With `since` ≥ the snapshot's seq only the newer tail is sent —
    the v2 polling fallback; otherwise the whole document."""
    site = access.site
    if since is not None and since >= site.snapshot_seq:
        rows = await documents.tail(db, site, since)
        return DocOut(snapshot="", updates=[documents.b64(r.update) for r in rows], seq=site.seq)
    rows = await documents.tail(db, site)
    return DocOut(
        snapshot=documents.b64(site.snapshot),
        updates=[documents.b64(r.update) for r in rows],
        seq=site.seq,
    )


@router.post("/sites/{site_id}/updates", response_model=SeqOut)
async def post_updates(body: UpdatesIn, access: Member, db: Db) -> SeqOut:
    seq = await documents.append(db, access.site.id, body.updates, access.user.id)
    return SeqOut(seq=seq)


@router.get(
    "/sites/{site_id}/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stream_site(
    request: Request,
    access: Member,
    db: Db,
    from_: Annotated[int | None, Query(alias="from", ge=0, le=MAX_SEQ)] = None,
    last_event_id: Annotated[int | None, Header(ge=0, le=MAX_SEQ)] = None,
) -> StreamingResponse:
    """SSE (04 §5): `hello`, then `update` (id = seq) for every change after `from` /
    `Last-Event-ID`, `gone` when access ends, a comment ping every 20 s; closes after ~280 s."""
    engine = db.bind
    assert isinstance(engine, AsyncEngine)
    since = from_ if from_ is not None else last_event_id if last_event_id is not None else 0
    site_id, user_id = access.site.id, access.user.id
    await db.close()  # don't hold a pooled connection for the stream's lifetime
    return StreamingResponse(
        stream.events(engine, site_id, user_id, hash_token(session_token(request)), since),
        media_type="text/event-stream",
        # no-transform: a compressing proxy (Next's own server does) would buffer the stream.
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/sites/{site_id}/awareness", status_code=204)
async def post_awareness(body: AwarenessIn, access: Member, db: Db) -> Response:
    """Presence (L2): this tab's pointer / selected section / caret, or null when it leaves.
    Never stored past a minute; fanned out by the stream with the poster's name and colour."""
    state = body.state.model_dump(exclude_none=True) if body.state else None
    await presence.publish(db, access.site.id, access.user.id, body.client, body.n, state)
    return Response(status_code=204)


@router.get("/sites/{site_id}/invites", response_model=list[InviteOut])
async def list_invites(access: Owner, db: Db) -> list[InviteOut]:
    return [InviteOut.model_validate(i) for i in await invites.pending(db, access.site.id)]


@router.post("/sites/{site_id}/invites", response_model=InviteCreated, status_code=201)
async def create_invite(
    body: InviteIn, request: Request, access: Owner, db: Db, settings: AppSettings
) -> InviteCreated:
    """L4. Emails the link when email is on; otherwise (and always in the demo) returns it so the
    owner can share it. Only an account with the invited address can accept it."""
    await limits.hit(db, f"invite:{limits.client_ip(request)}", 30, limits.HOUR)
    await limits.hit(db, f"invite-user:{access.user.id}", 20, limits.DAY)
    invite, link, emailed = await invites.create_invite(db, access, body.email, settings)
    return InviteCreated(invite=InviteOut.model_validate(invite), emailed=emailed, link=link)


@router.delete("/sites/{site_id}/invites/{invite_id}", status_code=204)
async def revoke_invite(invite_id: uuid.UUID, access: Owner, db: Db) -> Response:
    await invites.revoke(db, access.site.id, invite_id)
    return Response(status_code=204)


@router.delete("/sites/{site_id}/members/{user_id}", status_code=204)
async def remove_member(user_id: uuid.UUID, access: Owner, db: Db) -> Response:
    """L4. Their next request is 404; an open editor of theirs gets `gone` on the stream."""
    await invites.remove_member(db, access, user_id)
    return Response(status_code=204)


@router.get("/sites/{site_id}/snapshots", response_model=list[SnapshotOut])
async def list_snapshots(access: Member, db: Db) -> list[SnapshotOut]:
    """L5: the newest versions first."""
    rows = await db.execute(
        select(SiteSnapshot, User.name)
        .outerjoin(User, User.id == SiteSnapshot.author_id)
        .where(SiteSnapshot.site_id == access.site.id)
        .order_by(SiteSnapshot.created_at.desc())
    )
    return [
        SnapshotOut(id=s.id, label=s.label, author=name, created_at=s.created_at)
        for s, name in rows
    ]


@router.get("/sites/{site_id}/snapshots/{snapshot_id}", response_model=SnapshotContent)
async def get_snapshot(snapshot_id: uuid.UUID, access: Member, db: Db) -> SnapshotContent:
    snap = await db.get(SiteSnapshot, snapshot_id)
    if snap is None or snap.site_id != access.site.id:
        raise ApiError("not_found", "That version is gone")
    return SnapshotContent(
        id=snap.id,
        label=snap.label,
        created_at=snap.created_at,
        content=SiteContentModel(**snap.content),
    )


@router.post("/sites/{site_id}/snapshots", status_code=204)
async def save_snapshot(access: Member, db: Db) -> Response:
    """L5: keep the current state as "Before restore" (the browser calls this before it
    restores an older version, so the restore itself can be undone from history too)."""
    await limits.hit(db, f"snapshot:{access.user.id}", 10, limits.HOUR)
    # Under the row lock: a compaction can't fold tail rows away mid-read, and two calls can't
    # both trim at once.
    site = await documents.lock_site(db, access.site.id)
    content = await documents.current_content(db, site)
    await history.take(db, site.id, content, "Before restore", access.user.id)
    await db.commit()
    return Response(status_code=204)


@router.get("/sites/{site_id}/submissions", response_model=list[SubmissionOut])
async def list_submissions(access: Member, db: Db) -> list[SubmissionOut]:
    """A2 (S14): the site's contact-form messages, newest first."""
    return [
        SubmissionOut(
            id=m.id,
            name=m.data.get("name", ""),
            email=m.data.get("email", ""),
            message=m.data.get("message", ""),
            read=m.read_at is not None,
            created_at=m.created_at,
        )
        for m in await visitors.inbox(db, access.site.id)
    ]


@router.post("/sites/{site_id}/submissions/read", status_code=204)
async def read_submissions(body: ReadIn, access: Member, db: Db) -> Response:
    """Marks read every message up to `up_to` (the newest one the inbox showed)."""
    await visitors.mark_read(db, access.site.id, body.up_to)
    return Response(status_code=204)


@router.post("/sites/{site_id}/ai/rewrite", response_model=RewriteOut)
async def ai_rewrite(
    body: RewriteIn, request: Request, access: Member, db: Db, settings: AppSettings
) -> RewriteOut:
    """A4: three rewrites of one text field. Changes nothing: the editor applies the one the
    person picks as an ordinary edit."""
    if not settings.gemini_api_key:  # unset or blank
        raise ApiError("unavailable", "Rewrite with AI is off on this Pagecraft")
    content = await documents.current_content(db, access.site)
    section = next((s for s in content["sections"] if s.get("id") == body.section_id), None)
    if section is None:
        raise ApiError("not_found", "That section is gone")
    limit = copy_ai.field_limit(str(section.get("type")), body.path)
    if limit is None:
        raise ApiError("validation", "Only text fields can be rewritten")
    user = access.user
    ip = limits.client_ip(request)
    if user.demo:
        mine = f"You've used the demo's {copy_ai.DEMO_PER_DAY} rewrites for today. {copy_ai.LATER}"
        await limits.hit(db, f"ai:{user.id}", copy_ai.DEMO_PER_DAY, limits.DAY, mine)
        await limits.hit(db, f"ai-ip:{ip}", copy_ai.DEMO_IP_PER_DAY, limits.DAY, mine)
        await limits.hit(db, "ai-demo-all", copy_ai.DEMO_ALL_PER_DAY, limits.DAY, copy_ai.ALL_USED)
    else:
        mine = f"You've used your {copy_ai.USER_PER_DAY} rewrites for today. {copy_ai.LATER}"
        await limits.hit(db, f"ai:{user.id}", copy_ai.USER_PER_DAY, limits.DAY, mine)
        # Per address too, so a handful of fresh accounts can't use up everyone's ceiling.
        await limits.hit(db, f"ai-user-ip:{ip}", copy_ai.USER_IP_PER_DAY, limits.DAY, mine)
        await limits.hit(db, "ai-all", copy_ai.ALL_PER_DAY, limits.DAY, copy_ai.ALL_USED)
    current = copy_ai.value_at(section.get("props", {}), body.path)
    field = ".".join(str(p) for p in body.path)
    prompt = copy_ai.build_prompt(
        str(content["site"].get("name", "")),
        str(section["type"]),
        field,
        current,
        body.brief,
        limit,
    )
    raw = await copy_ai.ask(settings, copy_ai.SYSTEM, prompt)
    suggestions = copy_ai.keep(raw, current, limit)
    if not suggestions:
        raise ApiError("unavailable", "No suggestion fit this field. Try again or change the brief")
    return RewriteOut(suggestions=suggestions, max=limit)


def _comment_out(c: Comment, author: User | None) -> CommentOut:
    return CommentOut(
        id=c.id,
        section_id=c.section_id,
        body=c.body,
        author=CommentAuthor(
            id=author.id if author else None,
            name=author.name if author else "Someone who left",
            colour=author.avatar_colour if author else "#8A8AA0",
        ),
        resolved=c.resolved_at is not None,
        created_at=c.created_at,
    )


@router.get("/sites/{site_id}/comments", response_model=list[CommentOut])
async def list_comments(access: Member, db: Db) -> list[CommentOut]:
    """A5: every comment on the site, oldest first (resolved ones too)."""
    rows = await db.execute(
        select(Comment, User)
        .outerjoin(User, User.id == Comment.author_id)
        .where(Comment.site_id == access.site.id)
        .order_by(Comment.created_at.desc())
        .limit(500)
    )
    return [_comment_out(c, u) for c, u in reversed(rows.all())]


@router.post("/sites/{site_id}/comments", response_model=CommentOut, status_code=201)
async def post_comment(body: CommentIn, access: Member, db: Db) -> CommentOut:
    """A5. Open editors hear about it over the stream (`comments` event) and refetch."""
    await limits.hit(db, f"comment:{access.user.id}", 60, limits.HOUR)
    comment = Comment(
        site_id=access.site.id,
        section_id=body.section_id,
        author_id=access.user.id,
        body=body.body,
    )
    db.add(comment)
    await db.commit()
    return _comment_out(comment, access.user)


@router.post("/sites/{site_id}/comments/{comment_id}/resolve", status_code=204)
async def resolve_comment(comment_id: uuid.UUID, access: Member, db: Db) -> Response:
    comment = await db.get(Comment, comment_id)
    if comment is None or comment.site_id != access.site.id:
        raise ApiError("not_found", "That comment is gone")
    comment.resolved_at = comment.resolved_at or dt.datetime.now(dt.UTC)
    await db.commit()
    return Response(status_code=204)


@router.post("/sites/{site_id}/duplicate", response_model=SiteCard, status_code=201)
async def duplicate_site(access: Member, db: Db, settings: AppSettings) -> SiteCard:
    """A6: a draft copy of the site as it is now, owned by whoever asked (their plan's limit
    applies). Members, history, comments and messages stay with the original."""
    await limits.hit(db, f"create-site:{access.user.id}", 20, limits.HOUR)
    content = await documents.current_content(db, access.site)
    name = f"{access.site.name[:55]} copy"
    new_id = uuid.uuid4()
    # Its own copies of uploaded images: deleting the original deletes the original's images.
    content, rows = await uploads.copy_images(db, content, access.site.id, new_id, settings)
    site = await sites.create_site(
        db,
        access.user,
        name=name,
        template_key=access.site.template,
        slug=await sites.slug_suggestion(db, slugs.slugify(name), None),
        content=content,
        site_id=new_id,
    )
    if rows:
        db.add_all(rows)
        await db.commit()
    return sites.card(
        site, "owner", await documents.current_content(db, site), settings, access.user
    )


@router.get("/sites/{site_id}/publish/diff", response_model=PublishDiff)
async def publish_diff(access: Member, db: Db) -> PublishDiff:
    """L6: what publishing now would change, per section (S8)."""
    version, changed, site_changed = await publish.publish_diff(db, access.site)
    return PublishDiff(
        version=version,
        changed=[SectionChange.model_validate(c) for c in changed],
        site_changed=site_changed,
    )


@router.post("/sites/{site_id}/publish", response_model=PublishOut)
async def publish_site(
    body: PublishIn, access: Member, db: Db, settings: AppSettings
) -> PublishOut:
    invites.require_verified(access.user, settings)
    # Each publish keeps a "Published vN" version; this stops a burst from churning the history.
    await limits.hit(db, f"publish:{access.user.id}", 30, limits.HOUR)
    if body.slug.strip().lower() != access.site.slug:
        if access.protected:
            raise ApiError("forbidden", PROTECTED)
        if not access.is_owner:
            raise ApiError("forbidden", "Only the site's owner can change its address")
    pub = await publish.publish_site(
        db,
        access.site.id,
        slug=body.slug,
        seo=body.seo.model_dump(),
        user_id=access.user.id,
        settings=settings,
    )
    pushed = None
    site = access.site  # the same row publish just updated
    if site.github_push and site.github_repo and github.enabled(settings):
        pushed = GithubLast.model_validate(await github.push_site(db, site, settings))
    return PublishOut(
        version=pub.version,
        slug=pub.slug,
        url=publish.site_url(pub.slug, settings),
        path=publish.site_path(pub.slug),
        github=pushed,
    )


@router.get(
    "/sites/{site_id}/export.zip",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}}},
)
async def export_site(access: Member, db: Db, settings: AppSettings) -> Response:
    """R4-2: the published page (or a never-published draft) as static files that open from
    disk, plus `pagecraft.json` for import."""
    await limits.hit(db, f"export:{access.user.id}", 30, limits.HOUR)
    files, _, _, linked = await export.files(db, access.site, settings)
    # Built in memory: export.IMAGE_BUDGET keeps it under Vercel's 4.5 MB response limit.
    return Response(
        export.zip_bytes(files),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{access.site.slug}.zip"',
            "Cache-Control": "no-store",
            "X-Pagecraft-Linked-Images": str(linked),  # Settings says how many stayed links
        },
    )


@router.post("/sites/{site_id}/unpublish", status_code=204)
async def unpublish_site(access: Member, db: Db, settings: AppSettings) -> Response:
    if access.protected:
        raise ApiError(
            "forbidden", "Demo sites stay up until the demo resets — sign up to try this"
        )
    await publish.unpublish_site(db, access.site, settings)
    return Response(status_code=204)


@router.patch("/sites/{site_id}", response_model=SiteDetail)
async def patch_site(body: PatchSite, access: Owner, db: Db, settings: AppSettings) -> SiteDetail:
    site = access.site
    tags: set[str] = set()
    if body.slug is not None and body.slug.strip().lower() != site.slug:
        if access.protected:
            raise ApiError("forbidden", PROTECTED)
        new_slug = body.slug.strip().lower()
        await publish.check_slug(db, new_slug, exclude=site.id)
        if site.published_at:
            tags |= {site_tag(site.slug), site_tag(new_slug)}
        if site.custom_domain:
            tags.add(domains.host_tag(site.custom_domain))
        site.slug = new_slug

    if body.name is not None or body.seo is not None:
        name = body.name.strip() if body.name is not None else None
        seo = publish.validate_seo(body.seo.model_dump()) if body.seo is not None else None

        def edit(site_map: Map, _: Array) -> None:
            if name is not None:
                crdt.set_text(site_map, "name", name)
            if seo is not None:
                seo_map = site_map.get("seo")
                if not isinstance(seo_map, Map):
                    site_map["seo"] = seo_map = Map({})
                crdt.set_text(seo_map, "title", seo["title"])
                crdt.set_text(seo_map, "description", seo["description"])
                seo_map["og_image"] = seo["og_image"]

        await documents.server_edit(db, site.id, edit, access.user.id)
        if name is not None:
            site.name = name
    await db.commit()
    if tags:
        await revalidate(sorted(tags), settings)
    return await sites.detail(db, await load_access(db, site.id, access.user), settings)


@router.delete("/sites/{site_id}", status_code=204)
async def delete_site(access: Owner, db: Db, settings: AppSettings) -> Response:
    if access.protected:
        raise ApiError(
            "forbidden", "Demo sites are deleted when the demo resets — sign up to try this"
        )
    site = access.site
    tags = [site_tag(site.slug)] if site.published_at else []
    if site.custom_domain:
        tags.append(domains.host_tag(site.custom_domain))
        await domains.release(settings, site.custom_domain)
    await sites.delete_site(db, site, settings)
    if tags:
        await revalidate(tags, settings)
    return Response(status_code=204)


@router.post("/uploads", response_model=UploadOut, status_code=201)
async def upload_image(
    db: Db,
    user: CurrentUser,
    settings: AppSettings,
    site_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
) -> UploadOut:
    access = await load_access(db, site_id, user)
    await limits.hit(db, f"upload:{user.id}", 60, limits.HOUR)  # M2: bounds what one user stores
    data = await file.read(uploads.MAX_BYTES + 1)
    if len(data) > uploads.MAX_BYTES:
        size = file.size or len(data)
        raise ApiError("file_too_large", uploads.too_large_message(size), status=413)
    image = await asyncio.to_thread(uploads.process, data)  # decoding must not stall the loop
    url = await uploads.store(db, access.site.id, image, settings)
    return UploadOut(url=url, width=image.width, height=image.height)
