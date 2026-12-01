"""Request / response models (06 §C, §D). One module: the v1 contract is small."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import ConfigDict, Field, field_validator

from app.schemas import ApiModel


class Health(ApiModel):
    ok: bool
    service: str
    version: str
    billing: bool = False  # Pro is on sale (Razorpay configured); the landing page reads it
    domains: bool = False  # custom domains are switched on (a Vercel token is set); same


# --- auth ---------------------------------------------------------------------------------------


class Me(ApiModel):
    id: uuid.UUID
    name: str
    email: str
    plan: Literal["free", "pro"]
    avatar_colour: str
    demo: bool
    # False only while email is on and the address isn't confirmed: publish and invites wait.
    verified: bool
    billing: bool  # Pro is on sale: false hides every "Upgrade" entry point


class SignUp(ApiModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)
    name: str = Field(min_length=1, max_length=80)

    @field_validator("email", mode="before")
    @classmethod
    def _strip_email(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class SignIn(ApiModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class DemoSignIn(ApiModel):
    as_: Literal["creator", "collaborator"] = Field(alias="as")


class TeammateOut(ApiModel):
    """A session for the demo teammate, for one browser tab (sent as `x-pagecraft-session`)."""

    token: str
    me: Me


# --- templates ----------------------------------------------------------------------------------


class SiteContentModel(ApiModel):
    """`SiteContent` (06 §D) — validated in depth by `app.sections`, kept loose here."""

    site: dict[str, Any]
    sections: list[dict[str, Any]]


class TemplateOut(ApiModel):
    key: str
    name: str
    business: str
    description: str
    premium: bool
    locked: bool
    preview_url: str
    content: SiteContentModel


# --- sites --------------------------------------------------------------------------------------


Status = Literal["draft", "published"]
Role = Literal["owner", "editor"]


class SiteCard(ApiModel):
    id: uuid.UUID
    name: str
    template: str
    slug: str
    status: Status
    published_url: str | None
    published_version: int
    updated_at: datetime
    role: Role
    protected: bool
    # Theme + the first sections (nav, hero) — the dashboard renders a live mini hero (R1).
    preview: SiteContentModel
    unread: int  # contact-form messages nobody opened yet (A2)
    views: list[int]  # visitors per day, last 30 days (A3)


class Member(ApiModel):
    id: uuid.UUID
    name: str
    email: str
    role: Role
    avatar_colour: str


class SeoIn(ApiModel):
    title: str = Field(default="", max_length=70)
    description: str = Field(default="", max_length=160)
    og_image: str = Field(default="", max_length=300)


class SiteDetail(SiteCard):
    seo: SeoIn
    members: list[Member]
    published_at: datetime | None
    site_host: str
    ai_copy: bool  # "Rewrite with AI" is available (a Gemini key is set) (A4)


class SitesOut(ApiModel):
    sites: list[SiteCard]
    limit: int
    owned: int


class CreateSite(ApiModel):
    name: str = Field(min_length=1, max_length=60)
    template: str
    slug: str | None = Field(default=None, max_length=60)


class SlugCheck(ApiModel):
    slug: str
    available: bool
    reason: Literal["ok", "taken", "reserved", "invalid"]
    message: str
    suggestion: str | None


class PatchSite(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    slug: str | None = Field(default=None, max_length=60)
    seo: SeoIn | None = None


class DocOut(ApiModel):
    snapshot: str  # base64 Yjs update ("" when `since` made it unnecessary)
    updates: list[str]
    seq: int


class UpdatesIn(ApiModel):
    updates: list[str] = Field(min_length=1, max_length=200)


class SeqOut(ApiModel):
    seq: int


class PublishIn(ApiModel):
    slug: str = Field(max_length=60)
    seo: SeoIn


class GithubLast(ApiModel):
    """The last push to GitHub (D3)."""

    at: datetime
    ok: bool
    version: int | None
    message: str
    url: str | None


class GithubStatus(ApiModel):
    available: bool  # the OAuth app is configured; false hides "Connect GitHub"
    login: str | None  # your GitHub account, once connected
    repo: str | None
    push_on_publish: bool
    last: GithubLast | None
    repos: list[str]  # yours, most recently pushed first
    suggestion: str | None  # `login/<slug>-site`, created on save if it doesn't exist


class GithubIn(ApiModel):
    repo: str | None = Field(default=None, max_length=140)
    push_on_publish: bool = False
    replace: bool = False  # the owner confirmed a push replaces an existing repo's files (M6)


class DnsRecord(ApiModel):
    type: str  # A, CNAME or TXT
    name: str  # as a registrar's DNS form wants it: "@", "www", "_vercel"…
    value: str


class DomainStatus(ApiModel):
    """S16 Settings → Domain (D1)."""

    available: bool  # a Vercel token is set; false → "custom domains aren't switched on"
    allowed: bool  # this account may attach one (not a demo sandbox)
    reason: str | None  # why not, when `allowed` is false
    domain: str | None
    status: Literal["none", "pending", "live"]
    records: list[DnsRecord]  # what to add at the registrar while pending
    problem: str | None  # what's in the way (or that Vercel couldn't be reached)
    redirect: str | None  # `www.` + an apex domain, redirected to it


class DomainIn(ApiModel):
    domain: str = Field(max_length=300)


class HostOut(ApiModel):
    slug: str | None  # the site a live custom domain serves; null for any other host


class ImportPreview(ApiModel):
    """S18 dry run: what the dropped file would become, before anything is stored."""

    name: str
    slug: str  # the export's address
    available: bool
    suggestion: str | None  # a free address when `slug` is taken
    sections: int
    images: int
    template: str


class PublishOut(ApiModel):
    version: int
    slug: str
    url: str
    path: str
    github: GithubLast | None = None  # set when the site pushes on publish (never blocks it)


class SectionChange(ApiModel):
    section_id: str
    type: str
    change: Literal["added", "edited", "removed"]


class PublishDiff(ApiModel):
    """L6: the draft against the last publication. `version` is null before the first publish;
    `site_changed` means the name, theme or section order changed."""

    version: int | None
    changed: list[SectionChange]
    site_changed: bool


class UploadOut(ApiModel):
    url: str
    width: int
    height: int


# --- public -------------------------------------------------------------------------------------


class PublishedSite(ApiModel):
    slug: str
    version: int
    content: SiteContentModel
    seo: SeoIn
    plan: Literal["free", "pro"]
    template: str
    # Made in a landing-page demo sandbox: the page is noindexed and carries a banner (H1).
    demo: bool
    published_at: datetime
    custom_domain: str | None = None  # live only: canonical and og:url point at it (D2)


# --- presence (L2) ------------------------------------------------------------------------------


class Strict(ApiModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class YId(Strict):
    client: int = Field(ge=0, le=2**53)
    clock: int = Field(ge=0, le=2**53)


class RelPos(Strict):
    """`Y.relativePositionToJSON` output: where a caret sits, stable under concurrent edits."""

    type: YId | None = None
    tname: str | None = Field(default=None, max_length=40)
    item: YId | None = None
    assoc: int = Field(default=0, ge=-1, le=0)


class Caret(Strict):
    anchor: RelPos
    head: RelPos


class Pointer(Strict):
    s: str = Field(max_length=40)  # section id; x / y are fractions of that section's box
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class PresenceState(Strict):
    section: str | None = Field(default=None, max_length=40)
    pointer: Pointer | None = None
    caret: Caret | None = None


class AwarenessIn(Strict):
    client: int = Field(ge=0, le=2**53)  # the tab's Y.Doc clientID
    n: int = Field(ge=1, le=2**53)  # the tab's post counter: later posts win
    state: PresenceState | None  # null = this tab is leaving


# --- invites, members, password reset (L4) ------------------------------------------------------


class InviteIn(ApiModel):
    email: str = Field(max_length=254, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")


class InviteOut(ApiModel):
    id: uuid.UUID
    email: str
    expires_at: datetime


class InviteCreated(ApiModel):
    invite: InviteOut
    emailed: bool
    # Only when the email didn't go out (email is off, or a demo invite): for the owner to share.
    link: str | None


class InvitePreview(ApiModel):
    site_name: str
    invited_by: str | None
    email: str
    status: Literal["pending", "used", "expired"]
    demo: bool


class VerifyIn(ApiModel):
    token: str = Field(min_length=10, max_length=100)


class ForgotIn(ApiModel):
    email: str = Field(min_length=3, max_length=254)


class ForgotOut(ApiModel):
    # False: email is off, so no link can be sent (the screen says so; it never shows one).
    email_on: bool


class ResetIn(ApiModel):
    token: str = Field(min_length=10, max_length=100)
    password: str = Field(min_length=8, max_length=200)


# --- version history (L5) -----------------------------------------------------------------------


class SnapshotOut(ApiModel):
    id: uuid.UUID
    label: str
    author: str | None
    created_at: datetime


class SnapshotContent(ApiModel):
    id: uuid.UUID
    label: str
    created_at: datetime
    content: SiteContentModel


# --- billing (A1) -------------------------------------------------------------------------------


class BillingOut(ApiModel):
    plan: Literal["free", "pro"]
    enabled: bool  # false: Pro isn't on sale yet (no Razorpay keys)
    test_mode: bool
    price: str
    status: str | None  # the subscription's Razorpay status, if one was started
    current_end: datetime | None


class SubscribeOut(ApiModel):
    subscription_id: str
    short_url: str  # Razorpay's hosted checkout


# --- contact form + inbox (A2) ------------------------------------------------------------------


class SubmissionIn(ApiModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # a blank name or message is refused

    name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=254, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")
    message: str = Field(min_length=1, max_length=2000)
    website: str = Field(default="", max_length=300)  # honeypot: people never see it


class ReadIn(ApiModel):
    up_to: datetime


class SubmissionOut(ApiModel):
    id: uuid.UUID
    name: str
    email: str
    message: str
    read: bool
    created_at: datetime


# --- AI copy (A4) -------------------------------------------------------------------------------


class RewriteIn(ApiModel):
    section_id: str = Field(max_length=40)
    # Into the section's props, e.g. ["headline"] or ["items", 2, "title"].
    path: list[str | int] = Field(min_length=1, max_length=4)
    brief: str = Field(default="", max_length=200)  # "for a bakery in Indiranagar"


class RewriteOut(ApiModel):
    suggestions: list[str]  # up to three, each within `max`
    max: int


# --- comments (A5) ------------------------------------------------------------------------------


class CommentIn(ApiModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    section_id: str = Field(min_length=1, max_length=40)
    body: str = Field(min_length=1, max_length=1000)


class CommentAuthor(ApiModel):
    id: uuid.UUID | None
    name: str
    colour: str


class CommentOut(ApiModel):
    id: uuid.UUID
    section_id: str
    body: str
    author: CommentAuthor
    resolved: bool
    created_at: datetime
