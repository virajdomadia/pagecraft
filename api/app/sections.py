"""The pydantic mirror of the section registry (`web/src/sections/`), used to validate a site's
document on publish (04 §2, §6). Hand-kept — the one duplicated contract.

Drift guard: `catalog_summary()` (types → variants, every field's kind and max length) is
compared with `tests/catalog.snapshot.json` by `tests/test_sections.py`, and the web compares
its own registry with the same file (`web/src/sections/catalog.test.ts`). Change a limit on one
side only and one of the two suites fails.

Shape (04 §2): `{ site: { name, theme, seo }, sections: [{ id, type, variant, props }] }`.
Text is plain (no HTML anywhere); links are `#anchor`, `http(s)://`, `mailto:` or `tel:`;
images are template photos (`/templates/…`), Pagecraft media (`/api/media/…`) or the Blob
store. Alt text is required whenever an image is set.
"""

import re
from types import UnionType
from typing import Annotated, Any, Literal, get_args, get_origin

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

MAX_SECTIONS = 30
MAX_STYLES = 12

PALETTES = (
    "espresso",
    "blush",
    "paper",
    "iron",
    "graphite",
    "bistro",
    "sage",
    "midnight",
    "custom",  # the owner's own `accent` and `background`; the web derives the rest
)
FONT_PAIRS = (
    "fraunces-inter",
    "playfair-karla",
    "dmserif-dmsans",
    "oswald-inter",
    "spacegrotesk-inter",
    "cormorant-manrope",
)
# Fonts an owner can choose one by one, in place of the pair's (web/src/lib/fonts.ts).
FONTS = (
    "fraunces",
    "playfair",
    "dmserif",
    "cormorant",
    "lora",
    "tiro",
    "inter",
    "dmsans",
    "manrope",
    "grotesk",
    "poppins",
    "hind",
    "karla",
    "nunito",
    "quicksand",
    "baloo2",
    "mukta",
    "oswald",
    "bebas",
    "anton",
    "caveat",
    "kalam",
)
HEADING_ONLY = {
    "fraunces",
    "playfair",
    "dmserif",
    "cormorant",
    "grotesk",
    "oswald",
    "bebas",
    "anton",
    "caveat",
}
BODY_FONTS = tuple(f for f in FONTS if f not in HEADING_ONLY)
RADII = ("sharp", "soft", "round")
TONES = ("default", "surface", "accent")
ICONS = (
    "cup",
    "leaf",
    "clock",
    "wifi",
    "star",
    "heart",
    "scissors",
    "sparkle",
    "dumbbell",
    "bolt",
    "shield",
    "truck",
    "pin",
    "phone",
    "calendar",
    "chef",
    "wine",
    "palette",
    "pen",
    "camera",
    "check",
    "gift",
)

VARIANTS: dict[str, tuple[str, ...]] = {
    "nav": ("inline", "centered", "pill", "split", "bold", "menu"),
    "hero": (
        "split",
        "full",
        "centered",
        "photo-left",
        "panel",
        "panel-center",
        "text",
        "top-photo",
        "overlap",
        "framed",
        "circle",
        "tall",
    ),
    "features": (
        "grid-3",
        "icons",
        "rows",
        "grid-2",
        "steps",
        "list",
        "centered",
        "columns",
        "filled",
        "timeline",
        "two-side",
    ),
    "gallery": (
        "grid",
        "mosaic",
        "strip",
        "pair",
        "banner",
        "masonry",
        "polaroid",
        "circles",
        "full",
        "zigzag",
        "tall",
    ),
    "testimonials": ("cards", "spotlight", "strip", "big", "two", "bubbles", "lines"),
    "pricing": ("cards", "table", "list", "centered", "filled", "minimal"),
    "faq": ("accordion", "two-column", "cards", "boxes", "centered", "numbered", "three"),
    "contact": ("details", "split", "centered", "photo-left", "boxes", "form-side", "bar"),
    "banner": (
        "center",
        "left",
        "bottom",
        "box",
        "frame",
        "half",
        "half-left",
        "slant",
        "colour",
        "gradient",
        "strip",
    ),
    "cta": ("band", "card", "plain", "filled", "outline", "left"),
    "footer": ("simple", "columns", "centered", "big", "bar", "bold"),
}

_LINK_RE = re.compile(r"^(#[A-Za-z0-9_-]*|https?://[^\s<>\"]+|mailto:[^\s<>\"]+|tel:[+0-9 ()-]+)$")
_IMAGE_RE = re.compile(
    r"^(/templates/[A-Za-z0-9/_.-]+|/api/media/[A-Za-z0-9_.-]+"
    r"|https://[a-z0-9]+\.public\.blob\.vercel-storage\.com/[A-Za-z0-9/_.%-]+)$"
)
_ANCHOR_RE = re.compile(r"^[a-z0-9-]{0,40}$")
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_COLOUR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _link(value: str) -> str:
    if value and not _LINK_RE.match(value):
        raise ValueError("Links must start with #, https://, mailto: or tel:")
    return value


def _image_url(value: str) -> str:
    if value and not _IMAGE_RE.match(value):
        raise ValueError("Images must be uploaded to Pagecraft or come from the template library")
    return value


def _anchor(value: str) -> str:
    if not _ANCHOR_RE.match(value):
        raise ValueError("Anchors are lower-case letters, digits and dashes")
    return value


def _item_id(value: str) -> str:
    if not _ID_RE.match(value):
        raise ValueError("Invalid id")
    return value


def _colour(value: str) -> str:
    if value and not _COLOUR_RE.match(value):
        raise ValueError("Colours look like #2F5D45")
    return value


# Plain-text fields (a `Y.Text` in the document), by maximum length.
T24 = Annotated[str, Field(max_length=24)]
T32 = Annotated[str, Field(max_length=32)]
T40 = Annotated[str, Field(max_length=40)]
T60 = Annotated[str, Field(max_length=60)]
T70 = Annotated[str, Field(max_length=70)]
T80 = Annotated[str, Field(max_length=80)]
T90 = Annotated[str, Field(max_length=90)]
T120 = Annotated[str, Field(max_length=120)]
T140 = Annotated[str, Field(max_length=140)]
T160 = Annotated[str, Field(max_length=160)]
T200 = Annotated[str, Field(max_length=200)]
T220 = Annotated[str, Field(max_length=220)]
T240 = Annotated[str, Field(max_length=240)]
T280 = Annotated[str, Field(max_length=280)]
T320 = Annotated[str, Field(max_length=320)]
T400 = Annotated[str, Field(max_length=400)]
T600 = Annotated[str, Field(max_length=600)]
Href = Annotated[str, Field(max_length=300), AfterValidator(_link)]
ImageUrl = Annotated[str, Field(max_length=300), AfterValidator(_image_url)]
Anchor = Annotated[str, AfterValidator(_anchor)]
ItemId = Annotated[str, AfterValidator(_item_id)]
Colour = Annotated[str, AfterValidator(_colour)]
Tone = Literal["default", "surface", "accent"]
Icon = Literal[ICONS]  # type: ignore[valid-type]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Link(Strict):
    label: T32 = ""
    href: Href = ""


class Image(Strict):
    url: ImageUrl = ""
    alt: T140 = ""

    @model_validator(mode="after")
    def _alt_required(self) -> "Image":
        if self.url and not self.alt.strip():
            raise ValueError("Every image needs alt text")
        return self


class NavLink(Strict):
    id: ItemId
    label: T32
    href: Href = ""


class Feature(Strict):
    id: ItemId
    icon: Icon = "star"  # pyright: ignore[reportInvalidTypeForm]
    title: T60
    body: T220 = ""
    meta: T32 = ""


class Photo(Strict):
    id: ItemId
    url: ImageUrl
    alt: T140
    caption: T80 = ""

    @model_validator(mode="after")
    def _alt_required(self) -> "Photo":
        if self.url and not self.alt.strip():
            raise ValueError("Every image needs alt text")
        return self


class Quote(Strict):
    id: ItemId
    quote: T320
    name: T60
    role: T60 = ""


class Plan(Strict):
    id: ItemId
    name: T40
    price: T24
    period: T24 = ""
    features: T400 = ""  # one per line
    cta: Link = Field(default_factory=Link)
    featured: bool = False


class Faq(Strict):
    id: ItemId
    question: T140
    answer: T600


class DesignPhoto(Strict):
    url: ImageUrl = ""  # decoration behind the words, so it has no alt text


Focus = Literal["", "center", "top", "bottom", "left", "right"]
Edge = Literal["", "wave", "curve", "slant", "zigzag", "torn", "scallops", "rounded"]
EdgeSize = Literal["", "small", "medium", "large"]
Line = Literal["", "none", "thin", "thick"]


class Design(Strict):
    """How an owner changed one section's look; the web draws it (web/src/sections/design.ts).
    An empty string, None or False is Auto: the layout and the theme decide."""

    bg: Literal["", "colour", "fade", "photo"] = ""
    bgColour: Colour = ""
    bgColour2: Colour = ""
    bgDirection: Literal["", "down", "right", "diagonal"] = ""
    bgPhoto: DesignPhoto = Field(default_factory=DesignPhoto)
    bgTint: Literal["", "dark", "light"] = ""
    bgShade: Annotated[int, Field(ge=0, le=90)] | None = None
    bgFocus: Focus = ""
    headColour: Colour = ""
    textColour: Colour = ""
    cardColour: Colour = ""
    headSize: Annotated[int, Field(ge=60, le=200)] | None = None
    textSize: Annotated[int, Field(ge=80, le=150)] | None = None
    align: Literal["", "left", "center", "right"] = ""
    padTop: Annotated[int, Field(ge=0, le=240)] | None = None
    padBottom: Annotated[int, Field(ge=0, le=240)] | None = None
    height: Annotated[int, Field(ge=0, le=100)] | None = None
    width: Annotated[int, Field(ge=480, le=1600)] | None = None
    gap: Annotated[int, Field(ge=0, le=96)] | None = None
    cols: Annotated[int, Field(ge=1, le=6)] | None = None
    colsPhone: Annotated[int, Field(ge=1, le=3)] | None = None
    photoShape: Literal["", "natural", "wide", "standard", "square", "tall", "circle"] = ""
    photoRadius: Annotated[int, Field(ge=0, le=80)] | None = None
    photoFocus: Focus = ""
    btnColour: Colour = ""
    btnStyle: Literal["", "filled", "outline", "link"] = ""
    btnShape: Literal["", "square", "soft", "pill"] = ""
    btnSize: Literal["", "small", "medium", "large"] = ""
    edgeTop: Edge = ""
    edgeTopSize: EdgeSize = ""
    edgeTopFlip: bool = False
    edgeBottom: Edge = ""
    edgeBottomSize: EdgeSize = ""
    edgeBottomFlip: bool = False
    lineTop: Line = ""
    lineBottom: Line = ""
    lineColour: Colour = ""
    cardBorder: Line = ""
    cardShadow: Literal["", "none", "soft", "strong"] = ""
    cardRadius: Annotated[int, Field(ge=0, le=40)] | None = None
    moveIn: Literal["", "fade", "up", "left", "right", "zoom", "focus", "each"] = ""
    moveWords: Literal["", "rise"] = ""
    moveBg: Literal["", "zoom", "drift"] = ""
    moveHover: Literal["", "lift", "grow", "glow"] = ""
    moveSpeed: Literal["", "calm", "quick"] = ""
    hideKicker: bool = False
    hideHeading: bool = False
    hideText: bool = False
    hideButtons: bool = False
    hidePhotos: bool = False
    hideIcons: bool = False
    hidePrices: bool = False
    hideCaptions: bool = False
    hidePhone: bool = False
    hideDesktop: bool = False


class Common(Strict):
    anchor: Anchor = ""
    tone: Tone = "default"
    design: Design = Field(default_factory=Design)


class NavProps(Common):
    brand: T40
    links: list[NavLink] = Field(default_factory=list, max_length=6)
    cta: Link = Field(default_factory=Link)


class HeroProps(Common):
    eyebrow: T60 = ""
    headline: T90
    body: T280 = ""
    image: Image = Field(default_factory=Image)
    cta: Link = Field(default_factory=Link)
    cta2: Link = Field(default_factory=Link)


class FeaturesProps(Common):
    kicker: T40 = ""
    heading: T80
    intro: T240 = ""
    items: list[Feature] = Field(default_factory=list, max_length=12)


class GalleryProps(Common):
    kicker: T40 = ""
    heading: T80 = ""
    images: list[Photo] = Field(default_factory=list, max_length=12)


class TestimonialsProps(Common):
    kicker: T40 = ""
    heading: T80 = ""
    items: list[Quote] = Field(default_factory=list, max_length=9)


class PricingProps(Common):
    kicker: T40 = ""
    heading: T80
    intro: T240 = ""
    plans: list[Plan] = Field(default_factory=list, max_length=4)
    note: T160 = ""


class FaqProps(Common):
    kicker: T40 = ""
    heading: T80
    items: list[Faq] = Field(default_factory=list, max_length=12)


class ContactProps(Common):
    kicker: T40 = ""
    heading: T80
    body: T240 = ""
    address: T200 = ""
    hours: T200 = ""
    phone: T40 = ""
    email: T80 = ""
    cta: Link = Field(default_factory=Link)
    image: Image = Field(default_factory=Image)
    form: bool = False  # v3 A2: a message form posting to the site's inbox


class BannerProps(Common):
    size: Literal["small", "medium", "large", "full"] = "medium"
    eyebrow: T60 = ""
    heading: T90 = ""
    body: T280 = ""
    image: Image = Field(default_factory=Image)
    cta: Link = Field(default_factory=Link)


class CtaProps(Common):
    heading: T90
    body: T200 = ""
    cta: Link = Field(default_factory=Link)


class FooterProps(Common):
    brand: T40
    tagline: T140 = ""
    links: list[NavLink] = Field(default_factory=list, max_length=8)
    note: T120 = ""


PROPS: dict[str, type[Common]] = {
    "nav": NavProps,
    "hero": HeroProps,
    "features": FeaturesProps,
    "gallery": GalleryProps,
    "testimonials": TestimonialsProps,
    "pricing": PricingProps,
    "faq": FaqProps,
    "contact": ContactProps,
    "banner": BannerProps,
    "cta": CtaProps,
    "footer": FooterProps,
}

SectionType = Literal[
    "nav",
    "hero",
    "features",
    "gallery",
    "testimonials",
    "pricing",
    "faq",
    "contact",
    "banner",
    "cta",
    "footer",
]


class Section(Strict):
    id: ItemId
    type: SectionType
    variant: str
    props: dict[str, Any]


class Theme(Strict):
    palette: Literal[PALETTES]  # type: ignore[valid-type]
    fonts: Literal[FONT_PAIRS]  # type: ignore[valid-type]
    radius: Literal[RADII]  # type: ignore[valid-type]
    accent: Colour = ""
    background: Colour = ""
    # The whole site's text; an empty string is Auto (the pair decides).
    headFont: Literal[("", *FONTS)] = ""  # type: ignore[valid-type]
    bodyFont: Literal[("", *BODY_FONTS)] = ""  # type: ignore[valid-type]
    typeSize: Literal["", "small", "large"] = ""
    headWeight: Literal["", "light", "bold"] = ""
    headCase: Literal["", "typed", "capitals"] = ""
    lineSpace: Literal["", "tight", "airy"] = ""


THEME_TEXT = ("headFont", "bodyFont", "typeSize", "headWeight", "headCase", "lineSpace")


class Seo(Strict):
    title: T70 = ""
    description: T160 = ""
    og_image: ImageUrl = ""


class SavedStyle(Strict):
    """A section's look, saved under a name to use on others (web/src/sections/looks.ts)."""

    id: ItemId
    name: T40
    tone: Tone = "default"
    design: Design = Field(default_factory=Design)


class SiteMeta(Strict):
    name: T60
    theme: Theme
    seo: Seo
    # The editor stops at MAX_STYLES; two people saving at once may go over, which must never
    # keep a site from publishing.
    styles: list[SavedStyle] = Field(default_factory=list, max_length=2 * MAX_STYLES)


class SiteContent(Strict):
    site: SiteMeta
    sections: list[dict[str, Any]] = Field(max_length=MAX_SECTIONS)


class ContentError(ValueError):
    """Validation failure that names the section (06 §C: 422 `invalid_content`)."""

    def __init__(self, message: str, section_id: str | None = None, field: str | None = None):
        super().__init__(message)
        self.message = message
        self.section_id = section_id
        self.field = field


def _first_error(exc: ValidationError) -> tuple[str, str]:
    """(path, the problem in plain words to follow it): " is 500 characters; the limit is 90"."""
    err = exc.errors()[0]
    path = ".".join(str(p) for p in err["loc"])
    ctx, value = err.get("ctx") or {}, err.get("input")
    if err["type"] == "string_too_long" and isinstance(value, str):
        return path, f" is {len(value)} characters; the limit is {ctx.get('max_length')}"
    if err["type"] == "too_long" and isinstance(value, list):
        return path, f" has {len(value)} items; the limit is {ctx.get('max_length')}"
    if err["type"] == "missing":
        return path, " is missing"
    return path, ": " + str(err["msg"]).removeprefix("Value error, ")


def _words(path: str) -> str:
    """`items.0.title` → `items #1 title`."""
    return " ".join(
        f"#{int(p) + 1}" if p.isdigit() else p.replace("_", " ") for p in path.split(".")
    )


def validate_content(content: Any) -> dict[str, Any]:
    """Validate a whole document export; returns it normalised (defaults filled in).

    Raises `ContentError` with the offending section's id, so the editor can select it."""
    try:
        doc = SiteContent.model_validate(content)
    except ValidationError as exc:
        path, msg = _first_error(exc)
        raise ContentError(f"{_words(path).capitalize()}{msg}", field=path) from exc

    seen: set[str] = set()
    sections: list[dict[str, Any]] = []
    for index, raw in enumerate(doc.sections):
        section_id = raw.get("id") if isinstance(raw, dict) else None
        sid = section_id if isinstance(section_id, str) else None
        try:
            section = Section.model_validate(raw)
        except ValidationError as exc:
            path, msg = _first_error(exc)
            kind = raw.get("type") if isinstance(raw, dict) else None
            if path == "type":
                msg = f"Section {index + 1} has an unknown type ({str(kind)[:40]})"
            else:
                msg = f"Section {index + 1}: {_words(path)}{msg}"
            raise ContentError(msg, sid, path) from exc
        if section.id in seen:
            raise ContentError(f"Section id {section.id} is used twice", section.id, "id")
        seen.add(section.id)
        if section.variant not in VARIANTS[section.type]:
            raise ContentError(
                f"{section.type.capitalize()} has no “{section.variant}” layout",
                section.id,
                "variant",
            )
        try:
            props = PROPS[section.type].model_validate(section.props)
        except ValidationError as exc:
            path, msg = _first_error(exc)
            label = section.type.capitalize()
            raise ContentError(f"The {label} {_words(path)}{msg}", section.id, path) from exc
        dumped = props.model_dump()
        # Only what the owner changed is stored: a section on Auto keeps the shape it always had.
        dumped["design"] = props.design.model_dump(exclude_defaults=True)
        if not dumped["design"]:
            del dumped["design"]
        sections.append(
            {
                "id": section.id,
                "type": section.type,
                "variant": section.variant,
                "props": dumped,
            }
        )
    site = doc.site.model_dump()
    # Only a site with its own colours stores them: an untouched theme stays as it was, so the
    # publish diff doesn't call it changed.
    site["theme"] = {k: v for k, v in site["theme"].items() if v}
    # Saved styles keep to the same rule: only what was changed, and no key without any.
    del site["styles"]
    if doc.site.styles:
        site["styles"] = [
            {
                "id": s.id,
                "name": s.name,
                **({} if s.tone == "default" else {"tone": s.tone}),
                "design": s.design.model_dump(exclude_defaults=True),
            }
            for s in doc.site.styles
        ]
    return {"site": site, "sections": sections}


def shape_problem(content: dict[str, Any]) -> str | None:
    """The structure every reader relies on, checked on every save (H2). Content limits stay
    at publish: two people typing at once may briefly go over a length, never off-shape."""
    site, sections = content.get("site"), content.get("sections")
    if not isinstance(site, dict) or not isinstance(sections, list):
        return "The document must have a site and a list of sections"
    if not isinstance(site.get("name", ""), str):
        return "site.name must be text"
    for key in ("theme", "seo"):
        if not isinstance(site.get(key, {}), dict):
            return f"site.{key} must be a map"
    if not all(isinstance(v, str) for v in site.get("seo", {}).values()):
        return "site.seo values must be text"
    styles = site.get("styles", [])
    if not isinstance(styles, list) or not all(
        isinstance(s, dict)
        and isinstance(s.get("id"), str)
        and isinstance(s.get("name"), str)
        and isinstance(s.get("design"), dict)
        for s in styles
    ):
        return "Every saved style needs an id, a name and a design"
    if len(styles) > 2 * MAX_STYLES:
        return f"A site has at most {MAX_STYLES} saved styles"
    if len(sections) > 2 * MAX_SECTIONS:
        return f"A site has at most {MAX_SECTIONS} sections"
    for section in sections:
        if not (
            isinstance(section, dict)
            and all(isinstance(section.get(k), str) for k in ("id", "type", "variant"))
            and isinstance(section.get("props"), dict)
        ):
            return "Every section needs an id, a type, a variant and props"
    return None


# --- drift guard ---------------------------------------------------------------------------------


def _field_summary(model: type[BaseModel]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, field in model.model_fields.items():
        ann = field.annotation
        max_len = next((m.max_length for m in field.metadata if hasattr(m, "max_length")), None)
        if isinstance(ann, type) and issubclass(ann, BaseModel):
            out[name] = {"kind": "object", "fields": _field_summary(ann)}
        elif getattr(ann, "__origin__", None) is list:
            (inner,) = ann.__args__  # type: ignore[union-attr]
            out[name] = {"kind": "list", "max": max_len, "item": _field_summary(inner)}
        elif get_origin(ann) is UnionType or type(None) in get_args(ann):  # a number, or Auto
            limits = {type(m).__name__: m for m in get_args(get_args(ann)[0])[1].metadata}
            out[name] = {"kind": "number", "min": limits["Ge"].ge, "max": limits["Le"].le}
        elif ann is bool:
            out[name] = {"kind": "bool"}
        elif getattr(ann, "__origin__", None) is Literal:
            out[name] = {"kind": "enum", "values": list(ann.__args__)}  # type: ignore[union-attr]
        else:
            out[name] = {"kind": "text", "max": max_len}
    return out


def catalog_summary() -> dict[str, Any]:
    """Everything the web registry must agree with, as plain JSON."""
    return {
        "palettes": list(PALETTES),
        "fonts": list(FONT_PAIRS),
        "text": {
            k: [v for v in get_args(Theme.model_fields[k].annotation) if v] for k in THEME_TEXT
        },
        "radii": list(RADII),
        "icons": list(ICONS),
        "max_sections": MAX_SECTIONS,
        "max_styles": MAX_STYLES,
        "style": _field_summary(SavedStyle),
        "sections": {
            t: {"variants": list(VARIANTS[t]), "props": _field_summary(PROPS[t])} for t in PROPS
        },
    }
