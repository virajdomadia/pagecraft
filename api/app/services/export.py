"""Static export (R4-2, 04 §12b): the published page as plain files that open from disk.

web renders the page (`POST {WEB_URL}/api/export` with the revalidate secret: React renders in
Node only) from the content with every image already rewritten to `images/{n}.{ext}`. This
module gathers those images, adds sitemap/robots/README and `pagecraft.json` (the document
export that import reads back) and zips it. Images come only from this site's own uploads, our
own Blob store under this site, or the template library on WEB_URL; any other URL is left as a
link and never fetched (this runs server-side).
"""

from __future__ import annotations

import base64
import datetime as dt
import io
import json
import re
import uuid
import zipfile
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import ApiError
from app.models import Publication, Site, SiteMember, Upload, User
from app.sections import ContentError, validate_content
from app.services import documents, uploads
from app.services.publish import site_url

if TYPE_CHECKING:
    import httpx

TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests swap in a mock
TIMEOUT = 20.0
FORMAT = "pagecraft"
TEMPLATE_URL = re.compile(r"^/templates/[A-Za-z0-9_-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*$")
FONT_PATH = re.compile(r"^fonts/[a-z0-9-]+\.woff2$")
EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
# H2: images go in up to this, the rest stay linked at their Pagecraft address, so the zip fits
# Vercel's 4.5 MB response and import's 4 MB upload (the page, fonts and json fit in the rest).
IMAGE_BUDGET = 3 * 1024 * 1024 + 512 * 1024


def image_urls(content: Any) -> list[str]:
    """Every image field's URL, in page order, once each. Saved styles come last: a photo the
    page doesn't show must not take the room of one it does."""
    found: dict[str, None] = {}

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                if k in uploads.IMAGE_KEYS and isinstance(v, str):
                    if v:
                        found[v] = None
                else:
                    walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(without_styles(content))
    walk(content)
    return list(found)


def without_styles(content: Any) -> Any:
    """The document as the page shows it: saved styles are for the editor."""
    if not (isinstance(content, dict) and isinstance(content.get("site"), dict)):
        return content
    site = {k: v for k, v in content["site"].items() if k != "styles"}
    return {**content, "site": site}


def rewrite(content: Any, new: Callable[[str], str]) -> Any:
    """`content` with every image field's URL replaced by `new(url)`."""
    if isinstance(content, dict):
        return {
            k: new(v) if k in uploads.IMAGE_KEYS and isinstance(v, str) and v else rewrite(v, new)
            for k, v in content.items()
        }
    if isinstance(content, list):
        return [rewrite(v, new) for v in content]
    return content


async def source(db: AsyncSession, site: Site) -> tuple[dict[str, Any], dict[str, Any], int]:
    """(content, seo, version): the published version, or the draft (validated as publish
    would) for a site that was never published."""
    pub = (
        await db.execute(
            select(Publication).where(
                Publication.site_id == site.id, Publication.version == site.published_version
            )
        )
    ).scalar_one_or_none()
    if pub is not None:
        # The publish dialog's SEO is what's live; the document carries it, so import keeps it.
        content = {**pub.content, "site": {**pub.content["site"], "seo": pub.seo}}
        return content, pub.seo, pub.version
    try:
        content = validate_content(await documents.current_content(db, site))
    except ContentError as exc:
        raise ApiError(
            "invalid_content",
            f"Fix this before exporting: {exc.message}",
            status=422,
            details={"section_id": exc.section_id, "field": exc.field},
        ) from exc
    return content, content["site"]["seo"], site.published_version


async def fetch(
    db: AsyncSession,
    client: httpx.AsyncClient,
    url: str,
    site_id: uuid.UUID,
    settings: Settings,
) -> tuple[bytes, str] | None:
    """(bytes, extension) of one of this site's images, or None (not ours / not an image)."""
    media = uploads.MEDIA_URL.match(url)
    if media:
        try:
            row = await db.get(Upload, uuid.UUID(media.group(1)))
        except ValueError:
            return None
        if row is None or row.site_id != site_id:
            return None
        return row.data, EXT.get(row.content_type, "jpg")
    if uploads.ours(url, settings, site_id):
        target = url
    elif TEMPLATE_URL.match(url) and ".." not in url:
        target = settings.web_url.rstrip("/") + url
    else:
        return None
    import httpx  # here, not at module load: see app/services/revalidate.py

    try:
        image = await uploads.fetch_image(client, target)
    except httpx.HTTPError:
        return None
    return (image.data, image.ext) if image else None


async def owner_plan(db: AsyncSession, site_id: uuid.UUID) -> str:
    plan = (
        await db.execute(
            select(User.plan)
            .join(SiteMember, SiteMember.user_id == User.id)
            .where(SiteMember.site_id == site_id, SiteMember.role == "owner")
        )
    ).scalar_one_or_none()
    return plan or "free"


def readme(name: str, url: str, linked: int) -> str:
    note = (
        f"""
{linked} images didn't fit in one download, so the page links to them where Pagecraft
keeps them: they load while the site is on Pagecraft. Save them next to `index.html` to keep
them for good.
"""
        if linked
        else ""
    )
    return f"""# {name}

This is the website made with Pagecraft at {url}, exported as plain files.

- Open `index.html` in a browser: it works from disk with no server.
- Host it anywhere that serves static files (GitHub Pages, Netlify, any web server).
  Once it has its own address, put that address in `sitemap.xml` and `robots.txt`.
- `pagecraft.json` is the page itself: every section, the theme and the SEO text. Import it
  back from the Pagecraft dashboard (Import, then drop this zip or that file) to edit the site
  again. `images` in it maps each image to its file in `images/`.

The contact form only sends messages from the page Pagecraft hosts.
{note}"""


async def files(
    db: AsyncSession, site: Site, settings: Settings
) -> tuple[dict[str, bytes], int, dict[str, Any], int]:
    """(path → bytes, version, seo, images left linked) for the zip and the GitHub push."""
    if settings.revalidate_secret is None:
        raise ApiError("unavailable", "Export isn't switched on for this Pagecraft")
    content, seo, version = await source(db, site)
    url = site_url(site.slug, settings)
    web = settings.web_url.rstrip("/")
    out: dict[str, bytes] = {}
    names: dict[str, str] = {}
    room, linked = IMAGE_BUDGET, 0
    shown = without_styles(content)
    on_page = set(image_urls(shown))
    import httpx

    async with httpx.AsyncClient(transport=TRANSPORT, timeout=TIMEOUT) as client:
        for image in image_urls(content):
            got = await fetch(db, client, image, site.id, settings)
            if got is not None and len(got[0]) > room:
                linked += image in on_page
            elif got is not None:
                room -= len(got[0])
                path = f"images/{len(names) + 1}.{got[1]}"
                names[image], out[path] = path, got[0]
        page = rewrite(shown, lambda u: names.get(u, web + u if u.startswith("/") else u))
        body = {
            "secret": settings.revalidate_secret.get_secret_value(),
            "content": page,
            "seo": {"title": seo.get("title", ""), "description": seo.get("description", "")},
            "badge": await owner_plan(db, site.id) != "pro",
            "url": url,
        }
        try:
            res = await client.post(f"{web}/api/export", json=body)
            rendered = res.json() if res.is_success else None
        except (httpx.HTTPError, ValueError):
            rendered = None
    if not (
        isinstance(rendered, dict)
        and isinstance(rendered.get("html"), str)
        and isinstance(rendered.get("css"), str)
        and isinstance(rendered.get("fonts"), dict)
    ):
        raise ApiError("unavailable", "The export couldn't be built just now. Try again")
    for path, data in rendered["fonts"].items():
        if FONT_PATH.match(path) and isinstance(data, str):
            out[path] = base64.b64decode(data)

    doc = {
        "format": FORMAT,
        "format_version": 1,
        "version": version,
        "slug": site.slug,
        "template": site.template,
        "exported_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "seo": seo,
        "content": content,
        "images": names,
    }
    out |= {
        "index.html": rendered["html"].encode(),
        "styles.css": rendered["css"].encode(),
        "pagecraft.json": json.dumps(doc, ensure_ascii=False, indent=2).encode(),
        "sitemap.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"<url><loc>{url}</loc></url></urlset>\n"
        ).encode(),
        "robots.txt": b"User-agent: *\nAllow: /\nSitemap: sitemap.xml\n",
        "README.md": readme(str(content["site"]["name"]), url, linked).encode(),
    }
    return out, version, seo, linked


def zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(files):
            zf.writestr(
                zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0)), files[path], zipfile.ZIP_DEFLATED
            )
    return buf.getvalue()
