"""AI copy (A4): three rewrites of one text field, from Google Gemini, on request.

Nothing here touches the document. The editor shows the suggestions and applies the one the
person clicks as an ordinary local edit (synced and undoable like typing). Every suggestion is
checked against the field's own length limit from `app.sections`; one that is too long is
dropped, never cut mid-word. Daily caps bound the cost: per user, tighter for demo sandboxes
(also per address, since each demo click is a new user) and one ceiling for the whole site.
"""

import logging
from typing import Any, get_args, get_origin

from pydantic import AfterValidator, BaseModel, ValidationError

from app.config import Settings
from app.errors import ApiError
from app.sections import PROPS

log = logging.getLogger(__name__)

TIMEOUT_MS = 30_000  # per model call
USER_PER_DAY = 40
DEMO_PER_DAY = 5
DEMO_IP_PER_DAY = 15
USER_IP_PER_DAY = 80  # real accounts from one address together
ALL_PER_DAY = 400  # Gemini free tier, billing off: 500 requests a day per model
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
    """One structured-output call to Gemini, retried once on the fallback model when the call
    fails; → the raw suggestions."""
    # Imported here, not at module load: the SDK adds ~1 s to a cold start (Tripsmith measured).
    import httpx
    from google import genai
    from google.genai import errors, types

    assert settings.gemini_api_key
    client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            timeout=TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_schema=Suggestions,
    )
    failure: Exception | None = None
    try:
        for model in dict.fromkeys([settings.ai_model, settings.ai_model_fallback]):
            try:
                response = await client.aio.models.generate_content(
                    model=model, contents=prompt, config=config
                )
                break
            except (errors.APIError, httpx.HTTPError, TimeoutError) as exc:
                log.warning(
                    "Gemini call failed: %s %s",
                    model,
                    getattr(exc, "code", None) or type(exc).__name__,
                )
                failure = exc
        else:
            if isinstance(failure, errors.APIError) and failure.code == 429:  # RESOURCE_EXHAUSTED
                busy = "The AI is busy right now. Try again in a minute"
                raise ApiError("unavailable", busy) from failure
            raise ApiError("unavailable", "The AI couldn't answer just now. Try again") from failure
        if not response.text:  # blocked or empty
            raise ApiError(
                "unavailable", "The AI had no suggestions for this text. Try a new brief"
            )
        try:
            return Suggestions.model_validate_json(response.text).suggestions
        except ValidationError as exc:
            log.warning("Gemini call failed: %s", type(exc).__name__)
            raise ApiError("unavailable", "The AI couldn't answer just now. Try again") from exc
    finally:
        await client.aio.aclose()


def keep(raw: list[str], current: str, limit: int) -> list[str]:
    """Up to three distinct suggestions within the limit; the current text isn't one."""
    out: list[str] = []
    for text in raw:
        text = text.strip()
        if text and len(text) <= limit and text != current.strip() and text not in out:
            out.append(text)
    return out[:3]
