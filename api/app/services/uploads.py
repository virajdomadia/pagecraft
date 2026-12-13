"""Image uploads (04 §8): ≤ 4 MB (Vercel refuses bodies over 4.5 MB before the API runs),
JPEG / PNG / WebP sniffed by Pillow (never trusted from the filename or the Content-Type),
≤ 25 megapixels, resized to ≤ 2000 px and re-encoded — which also strips EXIF, GPS included.

Storage: Vercel Blob (`sites/{site_id}/{uuid}.{ext}`) when `BLOB_READ_WRITE_TOKEN` is set;
otherwise the bytes go to the `uploads` table and are served at `/media/{id}` (through web's
`/api/*` rewrite: `/api/media/{id}`), so the editor works before the Blob store exists.
"""

from __future__ import annotations

import functools
import io
import logging
import re
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import ApiError
from app.models import Upload

# httpx and Pillow load on first use, not at module load: together they add ~0.3 s to a cold
# start, and only uploads, duplicates, imports and exports need them.
if TYPE_CHECKING:
    from types import ModuleType

    import httpx

log = logging.getLogger(__name__)

MAX_BYTES = 4 * 1024 * 1024
MAX_SIDE = 2000
FORMATS = {"JPEG", "PNG", "WEBP"}
BLOB_API = "https://blob.vercel-storage.com"
TIMEOUT = 15.0

MAX_PIXELS = 25_000_000  # checked before decoding; ~100 MB as RGBA


@functools.cache
def pillow() -> ModuleType:
    """`PIL.Image`, imported on first use with this app's pixel limit set."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = (
        MAX_PIXELS  # Pillow only *raises* at twice this; the check below won't wait
    )
    return Image


@dataclass
class Processed:
    data: bytes
    content_type: str
    ext: str
    width: int
    height: int


def too_large_message(size: int) -> str:
    return f"That image is {size / 1024 / 1024:.1f} MB: the limit is 4 MB"


def process(data: bytes) -> Processed:
    if len(data) > MAX_BYTES:
        raise ApiError("file_too_large", too_large_message(len(data)), status=413)
    Image = pillow()
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt, (width, height) = probe.format, probe.size
            probe.verify()
        if width * height > MAX_PIXELS:
            raise ApiError(
                "file_too_large",
                f"That image is {width}×{height}: the limit is 25 megapixels",
                status=413,
            )
        img = Image.open(io.BytesIO(data))
        img.draft("RGB", (MAX_SIDE, MAX_SIDE))  # JPEG: decode at a reduced scale
        img.load()
    except (Image.UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ApiError("unsupported_type", "Upload a JPEG, PNG or WebP image", status=415) from exc
    if fmt not in FORMATS:
        raise ApiError("unsupported_type", "Upload a JPEG, PNG or WebP image", status=415)

    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    if has_alpha:
        img.convert("RGBA").save(out, "PNG", optimize=True)
        content_type, ext = "image/png", "png"
    else:
        img.convert("RGB").save(out, "JPEG", quality=82, optimize=True, progressive=True)
        content_type, ext = "image/jpeg", "jpg"
    return Processed(out.getvalue(), content_type, ext, img.width, img.height)


async def store(
    db: AsyncSession,
    site_id: uuid.UUID,
    image: Processed,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    if settings.blob_read_write_token is not None:
        import httpx

        pathname = f"sites/{site_id}/{uuid.uuid4().hex}.{image.ext}"
        headers = {
            "Authorization": f"Bearer {settings.blob_read_write_token.get_secret_value()}",
            "x-api-version": "7",
            "x-content-type": image.content_type,
            "x-add-random-suffix": "0",
        }
        async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
            res = await client.put(f"{BLOB_API}/{pathname}", content=image.data, headers=headers)
        if not res.is_success:
            raise ApiError("unavailable", "Image storage is unavailable. Try again")
        return str(res.json()["url"])

    row = Upload(
        site_id=site_id,
        content_type=image.content_type,
        data=image.data,
        width=image.width,
        height=image.height,
    )
    db.add(row)
    await db.commit()
    return f"/api/media/{row.id}.{image.ext}"


async def delete_prefix(
    site_id: uuid.UUID, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
) -> None:
    """Delete a site's Blob objects (R6). DB-stored uploads go with the site's cascade."""
    if settings.blob_read_write_token is None:
        return
    headers = {
        "Authorization": f"Bearer {settings.blob_read_write_token.get_secret_value()}",
        "x-api-version": "7",
    }
    import httpx

    try:
        async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
            params = {"prefix": f"sites/{site_id}/"}
            while True:
                res = await client.get(f"{BLOB_API}/", params=params, headers=headers)
                res.raise_for_status()
                body = res.json()
                urls = [b["url"] for b in body.get("blobs", [])]
                if urls:
                    await client.post(f"{BLOB_API}/delete", json={"urls": urls}, headers=headers)
                if not body.get("hasMore") or not body.get("cursor"):
                    break
                params["cursor"] = body["cursor"]
    except Exception:  # orphaned images are harmless; the site row is already gone
        log.warning("Blob cleanup failed for site %s", site_id, exc_info=True)


MEDIA_URL = re.compile(r"^/api/media/([0-9a-f-]{36})(\.[a-z]+)?$")
IMAGE_KEYS = {"url", "og_image"}  # every ImageUrl field in app.sections


def blob_host(settings: Settings) -> str | None:
    """Our own store's public host, from the token (`vercel_blob_rw_<store id>_<secret>`)."""
    if settings.blob_read_write_token is None:
        return None
    parts = settings.blob_read_write_token.get_secret_value().split("_")
    return f"{parts[3].lower()}.public.blob.vercel-storage.com" if len(parts) >= 4 else None


def ours(url: str, settings: Settings, site_id: uuid.UUID) -> bool:
    """`url` is an image in our own Blob store under `site_id`: the only remote URL the server
    ever fetches (duplicate, export), so no field can point it anywhere else."""
    host = blob_host(settings)
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    return (
        host is not None
        and parts.scheme == "https"
        and parts.hostname == host
        and parts.netloc == host
        and port is None
        and parts.path.startswith(f"/sites/{site_id}/")
        and ".." not in parts.path
    )


async def fetch_image(client: httpx.AsyncClient, url: str) -> Processed | None:
    """At most MAX_BYTES, then the same Pillow sniff and re-encode as an upload."""
    data = bytearray()
    async with client.stream("GET", url) as res:
        if not res.is_success:
            return None
        async for chunk in res.aiter_bytes():
            data += chunk
            if len(data) > MAX_BYTES:
                return None
    try:
        return process(bytes(data))
    except ApiError:
        return None


async def copy_images(
    db: AsyncSession,
    content: dict[str, Any],
    src: uuid.UUID,
    dst: uuid.UUID,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[dict[str, Any], list[Upload]]:
    """A duplicate's own copies of the source site's uploads (A6) → (content with the new URLs,
    Upload rows to add once the new site exists). Template photos are shared files and stay.
    Only image fields are copied, and a Blob image only from our own store under the source
    site (never any other URL: this runs server-side)."""
    rows: list[Upload] = []
    copied: dict[str, str] = {}
    import httpx

    client = httpx.AsyncClient(transport=transport, timeout=TIMEOUT)

    async def copy(url: str) -> str:
        if url in copied:
            return copied[url]
        new = url
        media = MEDIA_URL.match(url)
        if media:
            row = await db.get(Upload, uuid.UUID(media.group(1)))
            if row is not None and row.site_id == src:
                clone = Upload(
                    id=uuid.uuid4(),
                    site_id=dst,
                    content_type=row.content_type,
                    data=row.data,
                    width=row.width,
                    height=row.height,
                )
                rows.append(clone)
                new = f"/api/media/{clone.id}{media.group(2) or ''}"
        elif ours(url, settings, src):
            image = await fetch_image(client, url)
            if image is not None:
                try:
                    new = await store(db, dst, image, settings, transport=transport)
                except ApiError:
                    pass  # the copy keeps pointing at the original's image
        copied[url] = new
        return new

    async def walk(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                k: await copy(v) if k in IMAGE_KEYS and isinstance(v, str) else await walk(v)
                for k, v in value.items()
            }
        if isinstance(value, list):
            return [await walk(v) for v in value]
        return value

    try:
        return await walk(content), rows
    finally:
        await client.aclose()
