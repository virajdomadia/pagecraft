"""Import (R4-4, 04 §12b): an export zip or a bare `pagecraft.json` back into a new draft site.

Everything here is untrusted. The upload is capped, a zip is read in memory only (nothing is
extracted, so no path is ever written) and refused when it has too many entries, a path that
climbs out (`..`, absolute) or more unpacked bytes than an export could hold; each read is capped
too, so a lying size header can't inflate. `pagecraft.json` must validate exactly as a publish
would (`validate_content`), and each image goes through the upload pipeline (Pillow sniff,
JPEG/PNG/WebP only, re-encoded) before it is stored for the new site. Nothing is fetched.
"""

import io
import json
import posixpath
import re
import zipfile
from dataclasses import dataclass
from typing import Any, Literal

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.errors import ApiError
from app.sections import ContentError, validate_content
from app.services import uploads
from app.services.export import image_urls

MAX_UPLOAD = 4 * 1024 * 1024  # Vercel refuses request bodies over 4.5 MB anyway
MAX_JSON = 1024 * 1024
MAX_ENTRIES = 200
MAX_UNPACKED = 40 * 1024 * 1024
# M4: bytes don't bound the work (a flat 25 MP PNG zips to almost nothing), so the images are
# counted and their pixels summed from the headers before any is decoded.
MAX_IMAGES = 40
MAX_TOTAL_PIXELS = 150_000_000
IMAGE_PATH = re.compile(r"^images/[A-Za-z0-9_-]{1,40}\.(jpg|jpeg|png|webp)$")


class ExportFile(BaseModel):
    """`pagecraft.json` (services/export.py). Unknown keys are ignored, so a later format that
    only adds keys still imports."""

    model_config = ConfigDict(extra="ignore")

    format: Literal["pagecraft"]
    version: int = 0
    slug: str = Field(default="", max_length=40)
    template: str = Field(default="", max_length=40)
    content: dict[str, Any]
    images: dict[str, str] = Field(default_factory=dict, max_length=200)


@dataclass
class Parsed:
    doc: ExportFile
    content: dict[str, Any]  # validated and normalised
    images: dict[str, bytes]  # image URL in `content` → its bytes from the zip


def bad(message: str, **details: Any) -> ApiError:
    return ApiError("invalid_export", message, status=422, details=details or None)


def _zip(data: bytes) -> tuple[bytes, dict[str, bytes]]:
    """(pagecraft.json, images/* by path) from an export zip, or `bad`."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise bad("That zip has too many files to be a Pagecraft export")
        if sum(i.file_size for i in infos) > MAX_UNPACKED:
            raise bad("That zip is too big unpacked to be a Pagecraft export")
        names = [i.filename for i in infos]
        if any(n.startswith(("/", "\\")) or ".." in n.replace("\\", "/").split("/") for n in names):
            raise bad("That zip has paths outside itself")
        # A zip of the export's folder works too: everything is read relative to pagecraft.json.
        found = sorted((n for n in names if posixpath.basename(n) == "pagecraft.json"), key=len)
        if not found:
            raise bad("No pagecraft.json in that zip. Use a zip downloaded from Pagecraft")
        prefix = found[0][: -len("pagecraft.json")]

        def read(name: str, cap: int) -> bytes:
            with zf.open(name) as f:
                out = f.read(cap + 1)
            if len(out) > cap:
                raise bad(f"{name.removeprefix(prefix)} is too big")
            return out

        doc = read(found[0], MAX_JSON)
        images = {
            n.removeprefix(prefix): read(n, uploads.MAX_BYTES)
            for n in names
            if n.startswith(prefix) and IMAGE_PATH.match(n.removeprefix(prefix))
        }
        return doc, images
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError, OSError):
        raise bad("That zip can't be read") from None


def read(data: bytes) -> Parsed:
    """An uploaded zip or JSON → the validated document and its images, or 422 `invalid_export`
    (naming the section when the content is what's wrong)."""
    if data[:4] == b"PK\x03\x04":
        raw, files = _zip(data)
    else:
        raw, files = data, {}
    if len(raw) > MAX_JSON:
        raise bad("pagecraft.json is too big")
    try:
        doc = ExportFile.model_validate(json.loads(raw))
    except (ValueError, ValidationError):
        raise bad("That isn't a Pagecraft export: upload the zip or its pagecraft.json") from None
    try:
        content = validate_content(doc.content)
    except ContentError as exc:
        section = next(
            (
                s
                for s in doc.content.get("sections", [])
                if isinstance(s, dict) and s.get("id") == exc.section_id
            ),
            None,
        )
        raise bad(
            exc.message,
            section_id=exc.section_id,
            field=exc.field,
            section_type=section.get("type") if section else None,
        ) from exc
    used = set(image_urls(content))
    images = {
        url: files[path]
        for url, path in doc.images.items()
        if url in used and isinstance(path, str) and path in files
    }
    _sniff(images, doc.images)
    return Parsed(doc, content, images)


def _sniff(images: dict[str, bytes], paths: dict[str, str]) -> None:
    """Headers only: each is a JPEG/PNG/WebP within the pixel limits (the preview says so too)."""
    if len(images) > MAX_IMAGES:
        raise bad(f"That export has {len(images)} images: an import takes up to {MAX_IMAGES}")
    total = 0
    for url, data in images.items():
        try:
            with Image.open(io.BytesIO(data)) as img:
                fmt, (w, h) = img.format, img.size
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            fmt, w, h = None, 0, 0
        if fmt not in uploads.FORMATS:
            raise bad(f"{paths[url]}: Upload a JPEG, PNG or WebP image")
        if w * h > uploads.MAX_PIXELS:
            raise bad(f"{paths[url]} is {w}×{h}: the limit is 25 megapixels")
        total += w * h
    if total > MAX_TOTAL_PIXELS:
        raise bad(
            f"Those images add up to {total // 1_000_000} megapixels: "
            f"an import takes up to {MAX_TOTAL_PIXELS // 1_000_000}"
        )


def process(images: dict[str, bytes], paths: dict[str, str]) -> dict[str, uploads.Processed]:
    """Each image through the upload pipeline; one that isn't a picture refuses the import."""
    out: dict[str, uploads.Processed] = {}
    for url, data in images.items():
        try:
            out[url] = uploads.process(data)
        except ApiError as exc:
            raise bad(f"{paths[url]}: {exc.message}") from exc
    return out
