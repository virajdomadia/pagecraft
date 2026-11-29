"""AI copy (A4): three rewrites of one text field, from Claude Haiku, on request.

Nothing here touches the document. The editor shows the suggestions and applies the one the
person clicks as an ordinary local edit (synced and undoable like typing). Every suggestion is
checked against the field's own length limit from `app.sections`; one that is too long is
dropped, never cut mid-word. Daily caps bound the cost: per user, tighter for demo sandboxes
(also per address, since each demo click is a new user) and one ceiling for the whole site.
"""

import logging
from typing import Any, get_args, get_origin

import anthropic
from pydantic import AfterValidator, BaseModel, ValidationError

from app.config import Settings
from app.errors import ApiError
from app.sections import PROPS

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"
USER_PER_DAY = 40
DEMO_PER_DAY = 5
DEMO_IP_PER_DAY = 15
USER_IP_PER_DAY = 80  # real accounts from one address together
ALL_PER_DAY = 400  # Haiku at ~1k tokens a call: well under a dollar a day at the ceiling
DEMO_ALL_PER_DAY = 100  # every demo sandbox together, so the demo can't use up real users' calls
# The caps are daily windows: each call frees up 24 hours after it was made.
LATER = "It's a daily limit: more open up within 24 hours"
ALL_USED = "Rewrite with AI has reached its daily limit. Try again tomorrow"

SYSTEM = (
    "You write website copy for small Indian businesses. You are given one field of a page "
    "and suggest three different rewrites of it. Plain text only: no quotes around it, no "
    "markdown, no emoji, no em dashes. Keep facts (names, prices, places, hours) that are in "
    "the current text; never invent new ones. Each rewrite must fit the character limit."
)


class Suggestions(BaseModel):
    suggestions: list[str]


def field_limit(section_type: str, path: list[str | int]) -> int | None:
    """The max length of the plain-text field at `path` in a section's props, or None when
    the path isn't a rewritable text field (links, images, anchors, ids, enums, flags)."""
    model: Any = PROPS.get(section_type)
    limit: int | None = None
    expect_index = False
    for part in path:
        if model is None or limit is not None or expect_index != isinstance(part, int):
            return None
        if isinstance(part, int):
            expect_index = False
            continue
        info = model.model_fields.get(part)
        if info is None:
            return None
        ann = info.annotation
        if get_origin(ann) is list:
            model, expect_index = get_args(ann)[0], True
        elif isinstance(ann, type) and issubclass(ann, BaseModel):
            model = ann
        elif ann is str and not any(isinstance(m, AfterValidator) for m in info.metadata):
            limit = next((m.max_length for m in info.metadata if hasattr(m, "max_length")), None)
            model = None if limit is None else model
        else:
            return None  # bools, enums
    return limit


def value_at(props: Any, path: list[str | int]) -> str:
    node = props
    for part in path:
        if isinstance(part, int):
            node = node[part] if isinstance(node, list) and 0 <= part < len(node) else None
        else:
            node = node.get(part) if isinstance(node, dict) else None
    return node if isinstance(node, str) else ""


def build_prompt(
    site_name: str, section_type: str, field: str, current: str, brief: str, limit: int
) -> str:
    return (
        f"Business: {site_name}\n"
        f"Section: {section_type}\nField: {field}\n"
        f"Character limit: {limit} (each rewrite must be {limit} characters or fewer)\n"
        f"What the owner wants: {brief or 'clearer and warmer, same meaning'}\n"
        f"Current text:\n{current or '(empty)'}"
    )


async def ask(settings: Settings, system: str, prompt: str) -> list[str]:
    """One structured-output call to Claude; → the raw suggestions."""
    assert settings.anthropic_api_key
    client = anthropic.AsyncAnthropic(
        api_key=settings.anthropic_api_key.get_secret_value(), timeout=30, max_retries=1
    )
    try:
        response = await client.messages.parse(
            model=MODEL,
            max_tokens=4000,  # room for adaptive thinking ahead of a short answer
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_format=Suggestions,
        )
    except anthropic.RateLimitError as exc:
        raise ApiError("unavailable", "The AI is busy right now. Try again in a minute") from exc
    except (anthropic.APIStatusError, anthropic.APIConnectionError, ValidationError) as exc:
        log.warning("Claude call failed: %s", type(exc).__name__)
        raise ApiError("unavailable", "The AI couldn't answer just now. Try again") from exc
    finally:
        await client.close()
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise ApiError("unavailable", "The AI had no suggestions for this text. Try a new brief")
    return response.parsed_output.suggestions


def keep(raw: list[str], current: str, limit: int) -> list[str]:
    """Up to three distinct suggestions within the limit; the current text isn't one."""
    out: list[str] = []
    for text in raw:
        text = text.strip()
        if text and len(text) <= limit and text != current.strip() and text not in out:
            out.append(text)
    return out[:3]
