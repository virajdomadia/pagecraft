"""The section contract: every seeded template validates and round-trips through a real Y.Doc;
invalid content names the section; the catalog matches the snapshot the web also checks."""

import copy
import json
from pathlib import Path

import pytest

from app.models import TEMPLATE_KEYS
from app.sections import (
    MAX_STYLES,
    THEME_TEXT,
    ContentError,
    catalog_summary,
    shape_problem,
    validate_content,
)
from app.services import crdt
from app.services.export import image_urls, rewrite, without_styles
from app.services.templates import load_templates, template

SNAPSHOT = Path(__file__).with_name("catalog.snapshot.json")
WEB_PUBLIC = Path(__file__).resolve().parents[2] / "web" / "public"


def test_blank_and_nine_templates_in_order_three_premium() -> None:
    specs = load_templates()
    assert [s.key for s in specs] == list(TEMPLATE_KEYS)
    assert len({s.showcase_slug for s in specs if s.showcase_slug}) == 9
    assert [s.key for s in specs if s.showcase_slug is None] == ["blank"]
    assert [s.key for s in specs if s.premium] == ["photographer", "boutique", "clinic"]


@pytest.mark.parametrize("spec", load_templates(), ids=lambda s: s.key)
def test_template_is_a_real_crdt_snapshot(spec) -> None:  # type: ignore[no-untyped-def]
    doc = crdt.load(spec.snapshot())
    assert crdt.export(doc) == spec.content
    assert validate_content(crdt.export(doc))["site"]["name"] == spec.content["site"]["name"]


@pytest.mark.parametrize("spec", load_templates(), ids=lambda s: s.key)
def test_template_images_exist(spec) -> None:  # type: ignore[no-untyped-def]
    text = json.dumps(spec.content)
    urls = {u for u in _strings(spec.content) if u.startswith("/templates/")}
    assert urls or spec.key == "blank", "every template ships photos"
    for url in urls:
        assert (WEB_PUBLIC / url.lstrip("/")).is_file(), url
    assert "lorem" not in text.lower()


def test_an_owners_own_colours() -> None:
    plain = validate_content(_cafe())["site"]["theme"]
    assert plain == {"palette": "espresso", "fonts": "fraunces-inter", "radius": "soft"}

    own = _cafe()
    own["site"]["theme"] |= {"palette": "custom", "accent": "#c2410c", "background": "#ffffff"}
    assert validate_content(own)["site"]["theme"] == own["site"]["theme"]
    assert crdt.export(crdt.load(crdt.build_update(own))) == own  # plain values, like the palette

    for bad in ("red", "#fff", "#12345g", "#ffffff;}"):
        own["site"]["theme"]["accent"] = bad
        with pytest.raises(ContentError, match="Colours look like"):
            validate_content(own)


def test_the_whole_sites_text_settings() -> None:
    own = _cafe()
    own["site"]["theme"] |= {"headFont": "baloo2", "bodyFont": "mukta", "typeSize": "large"}
    own["site"]["theme"] |= {"headWeight": "bold", "headCase": "capitals", "lineSpace": "airy"}
    assert validate_content(own)["site"]["theme"] == own["site"]["theme"]
    assert crdt.export(crdt.load(crdt.build_update(own))) == own  # plain values, like the pair

    auto = copy.deepcopy(own)
    auto["site"]["theme"] |= dict.fromkeys(THEME_TEXT, "")
    assert not set(THEME_TEXT) & set(validate_content(auto)["site"]["theme"])  # Auto isn't stored

    # Anton is for headings only.
    for key, bad in (("headFont", "comic"), ("bodyFont", "anton"), ("typeSize", "120%")):
        wrong = copy.deepcopy(own)
        wrong["site"]["theme"][key] = bad
        with pytest.raises(ContentError):
            validate_content(wrong)


def test_a_sections_own_design_is_stored_only_when_it_says_something() -> None:
    content = _cafe()
    hero = next(s for s in content["sections"] if s["type"] == "hero")

    def stored() -> dict | None:
        out = validate_content(content)["sections"]
        return next(s for s in out if s["id"] == hero["id"])["props"].get("design")

    assert stored() is None
    hero["props"]["design"] = {"align": "", "cols": None, "hideText": False}
    assert stored() is None  # all Auto
    look = {
        "bg": "photo",
        "bgPhoto": {"url": "/templates/cafe/beans.jpg"},
        "bgShade": 0,
        "headColour": "#ffffff",
        "headSize": 120.0,  # what a Yjs number arrives as
        "hidePhone": True,
        "edgeBottom": "wave",
        "edgeBottomFlip": True,
        "cardRadius": 24,
    }
    hero["props"]["design"] = look
    assert stored() == look
    assert crdt.export(crdt.load(crdt.build_update(content))) == content

    for bad in (
        {"cols": 7},
        {"padTop": -1},
        {"headColour": "red"},
        {"bg": "video"},
        {"bgPhoto": {"url": "https://evil.example/x.jpg"}},
        {"edgeTop": "spiky"},
        {"zIndex": 5},
    ):
        hero["props"]["design"] = bad
        with pytest.raises(ContentError):
            validate_content(content)


def test_saved_styles_travel_with_the_document() -> None:
    plain = _cafe()
    assert "styles" not in validate_content(plain)["site"]
    plain["site"]["styles"] = []
    assert "styles" not in validate_content(plain)["site"]
    assert shape_problem(_cafe()) is None

    content = _cafe()
    photo = {"bg": "photo", "bgPhoto": {"url": "/templates/cafe/beans.jpg"}, "bgShade": 40}
    content["site"]["styles"] = [
        {"id": "i_a", "name": "Dark one", "design": {"bg": "colour", "bgColour": "#112233"}},
        {"id": "i_b", "name": "Tinted", "tone": "surface", "design": {}},
        {"id": "i_c", "name": "Photo", "design": photo},
    ]
    assert crdt.export(crdt.load(crdt.build_update(content))) == content
    assert validate_content(content)["site"] == content["site"]
    assert shape_problem(content) is None

    good = content["site"]["styles"][0]
    for bad in (
        good | {"name": "x" * 41},
        good | {"id": "no spaces"},
        good | {"tone": "loud"},
        good | {"design": {"headColour": "red"}},
        good | {"design": {"bgPhoto": {"url": "https://evil.example/x.jpg"}}},
        good | {"extra": 1},
    ):
        content["site"]["styles"] = [bad]
        with pytest.raises(ContentError):
            validate_content(content)
    # Two people saving at once may go over the editor's limit; that never stops a publish.
    content["site"]["styles"] = [good | {"id": f"i_{n}"} for n in range(MAX_STYLES + 1)]
    assert len(validate_content(content)["site"]["styles"]) == MAX_STYLES + 1

    for broken in ({}, [1], [{"id": "i_a", "name": "x"}], [good] * (2 * MAX_STYLES + 1)):
        content["site"]["styles"] = broken
        assert shape_problem(content)


def test_a_saved_styles_photo_is_found_after_the_pages_own() -> None:
    content = _cafe()
    on_page = image_urls(content)
    own = "/api/media/9b2e4c1a-0000-4000-8000-000000000000.jpg"
    content["site"]["styles"] = [
        {"id": "i_a", "name": "Photo", "design": {"bg": "photo", "bgPhoto": {"url": own}}}
    ]
    assert image_urls(content) == [*on_page, own]
    moved = rewrite(content, lambda u: "images/9.jpg" if u == own else u)
    assert moved["site"]["styles"][0]["design"]["bgPhoto"]["url"] == "images/9.jpg"
    assert without_styles(content) == _cafe()


def _strings(value):  # type: ignore[no-untyped-def]
    if isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)
    elif isinstance(value, str):
        yield value


def _cafe() -> dict:
    return copy.deepcopy(template("cafe").content)


def test_invalid_variant_names_the_section() -> None:
    content = _cafe()
    content["sections"][1]["variant"] = "diagonal"
    with pytest.raises(ContentError) as info:
        validate_content(content)
    assert info.value.section_id == "s_hero01"
    assert "diagonal" in info.value.message


def test_too_long_headline_names_the_section_and_field() -> None:
    content = _cafe()
    content["sections"][1]["props"]["headline"] = "x" * 91
    with pytest.raises(ContentError) as info:
        validate_content(content)
    assert info.value.section_id == "s_hero01"
    assert info.value.field == "headline"


@pytest.mark.parametrize(
    "href",
    ["javascript:alert(1)", "data:text/html,hi", "ftp://x", "//evil.example"],
)
def test_unsafe_links_are_rejected(href: str) -> None:
    content = _cafe()
    content["sections"][1]["props"]["cta"]["href"] = href
    with pytest.raises(ContentError):
        validate_content(content)


def test_foreign_images_and_missing_alt_are_rejected() -> None:
    content = _cafe()
    content["sections"][1]["props"]["image"]["url"] = "https://evil.example/x.jpg"
    with pytest.raises(ContentError):
        validate_content(content)
    content = _cafe()
    content["sections"][1]["props"]["image"]["alt"] = " "
    with pytest.raises(ContentError) as info:
        validate_content(content)
    assert "alt" in info.value.message


def test_unknown_props_and_too_many_sections_are_rejected() -> None:
    content = _cafe()
    content["sections"][1]["props"]["html"] = "<script>"
    with pytest.raises(ContentError):
        validate_content(content)
    content = _cafe()
    content["sections"] = [dict(content["sections"][6], id=f"s_{i}") for i in range(31)]
    with pytest.raises(ContentError):
        validate_content(content)


def test_duplicate_section_ids_are_rejected() -> None:
    content = _cafe()
    content["sections"][2]["id"] = "s_hero01"
    with pytest.raises(ContentError) as info:
        validate_content(content)
    assert info.value.section_id == "s_hero01"


def test_catalog_matches_snapshot() -> None:
    """If this fails after an intentional change, regenerate the snapshot with
    `uv run python -m tests.write_catalog` and update web/src/sections to match."""
    assert catalog_summary() == json.loads(SNAPSHOT.read_text(encoding="utf-8"))
