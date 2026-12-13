"""Custom domains (D1/D2, 04 §7): a site's own domain, attached to the web project through the
Vercel Domains API. Vercel does the hard parts: proving ownership (a TXT record when the domain
is set up in another Vercel account), checking DNS, and issuing the certificate.

Takeover rules: a domain is claimed in our table before Vercel is asked (a unique column, so a
second site can't race in, and the owner's row is locked so one owner's adds go one at a time).
It only serves a page once Vercel says it's verified, its DNS points at us, and its
`_pagecraft` TXT record holds this site's token: every Pagecraft site shares one Vercel team, so
Vercel's `verified` alone proves nothing (a removed domain's DNS still points at us). A claim
that never goes live expires after a few days. `GET /sites/{id}/domain` is the panel's poll,
and the only place pending → live happens.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
import secrets
import uuid
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlsplit

import idna
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import ApiError
from app.models import Site, SiteMember, User
from app.schemas.models import DnsRecord, DomainStatus
from app.services import limits
from app.services.revalidate import revalidate, site_tag

if TYPE_CHECKING:
    import httpx

log = logging.getLogger(__name__)

TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests swap in a mock
API = "https://api.vercel.com"
DOH = "https://cloudflare-dns.com/dns-query"  # DNS over HTTPS: plain httpx, no resolver setup
EXPIRES = dt.timedelta(days=3)  # a claim that isn't live by then is released (M1)
TIMEOUT = 15.0
PER_OWNER = 3  # domains across all the sites one person owns
APEX_IP = "76.76.21.21"  # Vercel's documented defaults, if the config call doesn't say
CNAME = "cname.vercel-dns.com"
LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
TLD = re.compile(r"^(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$")  # never all digits: no IPs
# Ours (and Vercel's): a stranger must never be able to claim a host under these.
BLOCKED = ("virajdomadia.com", "vercel.app", "vercel.com", "vercel.dev", "now.sh", "pagecraft.app")
SPECIAL_TLDS = {
    "localhost",
    "local",
    "test",
    "example",
    "invalid",
    "internal",
    "onion",
    "home",
    "lan",
}
OFF = "Custom domains aren't switched on for this Pagecraft yet"
INVALID = "Enter a domain like kaapicorner.in or menu.kaapicorner.in"
UNPROVEN = (
    "Add the TXT record below to prove the domain is yours (it's set up in another Vercel account)"
)
NOT_PROVEN = (
    "Add the _pagecraft TXT record below so we know the domain is yours. "
    "It can take a few minutes to show up"
)
EXPIRED = "That domain wasn't connected within 3 days, so it was released. Add it again"
WAITING_DNS = (
    "Waiting for DNS: add the records below where you bought the domain. "
    "It can take a few minutes to an hour"
)


class VercelError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code


def enabled(settings: Settings) -> bool:
    return settings.vercel_domains_token is not None and bool(
        settings.vercel_domains_token.get_secret_value()
    )


def refusal(user: User) -> str | None:
    """The one gate. Open to every signed-in owner while Pro isn't on sale; to make it Pro-only
    again, return a reason here when `user.plan != "pro"`."""
    if user.demo:
        return "Demo sandboxes can't attach a domain. Create an account to try it"
    return None


def normalise(raw: str, settings: Settings) -> str:
    """Lower-case punycode hostname, or 422 `invalid_domain`."""
    name = raw.strip().lower().rstrip(".")
    try:
        name = idna.encode(name, uts46=True).decode("ascii") if name else ""
    except (idna.IDNAError, UnicodeError):
        name = ""
    labels = name.split(".")
    if (
        not name
        or len(name) > 253
        or len(labels) < 2
        or not all(LABEL.match(label) for label in labels)
        or not TLD.match(labels[-1])
        or labels[-1] in SPECIAL_TLDS
    ):
        raise ApiError("invalid_domain", INVALID, status=422)
    if name == (settings.domain_test_host or "").lower():
        return name
    ours = {*BLOCKED, settings.site_host.lower(), urlsplit(settings.web_url).hostname or ""}
    if any(name == b or name.endswith("." + b) for b in ours if b):
        raise ApiError("invalid_domain", "That's one of Pagecraft's own addresses", status=422)
    return name


def host_tag(name: str) -> str:
    return f"host:{name}"


# --- the Vercel Domains API ---------------------------------------------------------------------


async def _call(settings: Settings, method: str, path: str, body: Any = None) -> dict[str, Any]:
    import httpx  # here, not at module load: see app/services/revalidate.py

    assert settings.vercel_domains_token is not None
    team = settings.vercel_domains_team_id
    try:
        async with httpx.AsyncClient(
            base_url=API,
            transport=TRANSPORT,
            timeout=TIMEOUT,
            headers={"Authorization": f"Bearer {settings.vercel_domains_token.get_secret_value()}"},
        ) as client:
            res = await client.request(
                method, path, params={"teamId": team} if team else None, json=body
            )
    except httpx.HTTPError as exc:
        raise VercelError(0, "unreachable", str(exc)) from exc
    try:
        data = res.json() if res.content else {}
    except ValueError:
        data = {}
    if res.is_success:
        return data
    err = data.get("error") if isinstance(data, dict) else None
    err = err if isinstance(err, dict) else {}
    raise VercelError(res.status_code, str(err.get("code", "")), str(err.get("message", "")))


def _project(settings: Settings, name: str = "") -> str:
    base = f"/projects/{quote(settings.vercel_domains_project, safe='')}/domains"
    return f"{base}/{quote(name, safe='')}" if name else base


async def _remove(settings: Settings, name: str) -> None:
    """Remove `name` and, if it's the www redirect we made for it, `www.name`. Gone already is
    fine."""
    try:
        www = await _call(settings, "GET", "/v9" + _project(settings, f"www.{name}"))
        if www.get("redirect") == name:
            await _call(settings, "DELETE", "/v9" + _project(settings, f"www.{name}"))
    except VercelError as exc:
        if exc.status != 404:
            raise
    try:
        await _call(settings, "DELETE", "/v9" + _project(settings, name))
    except VercelError as exc:
        if exc.status != 404:
            raise


async def _proven(name: str, token: str | None) -> bool:
    """H1: `_pagecraft.<name>` holds this site's token, so whoever runs the DNS chose this site."""
    if not token:
        return False
    import httpx

    try:
        async with httpx.AsyncClient(transport=TRANSPORT, timeout=TIMEOUT) as client:
            res = await client.get(
                DOH,
                params={"name": f"_pagecraft.{name}", "type": "TXT"},
                headers={"accept": "application/dns-json"},
            )
        answers = res.json().get("Answer") or []
    except (httpx.HTTPError, ValueError, AttributeError):
        return False
    want = proof(token)
    return any(
        isinstance(a, dict) and str(a.get("data", "")).replace('" "', "").strip('"') == want
        for a in answers
    )


def proof(token: str) -> str:
    return f"pagecraft-verify={token}"


def _records(
    name: str, info: dict[str, Any], config: dict[str, Any], token: str
) -> list[DnsRecord]:
    apex = str(info.get("apexName") or name)
    sub = name[: -len(apex) - 1] if name != apex else ""
    out = [
        DnsRecord(type="TXT", name="_pagecraft" + (f".{sub}" if sub else ""), value=proof(token))
    ]
    if not info.get("verified"):
        for v in info.get("verification") or []:
            host = str(v.get("domain", ""))
            label = host[: -len(apex) - 1] if host.endswith("." + apex) else host
            out.append(
                DnsRecord(
                    type=str(v.get("type", "TXT")), name=label or "@", value=str(v.get("value", ""))
                )
            )
    cname = next(
        (
            str(c["value"]).rstrip(".")
            for c in config.get("recommendedCNAME") or []
            if c.get("value")
        ),
        CNAME,
    )
    if name == apex:
        ip = next(
            (str(r["value"][0]) for r in config.get("recommendedIPv4") or [] if r.get("value")),
            APEX_IP,
        )
        out += [
            DnsRecord(type="A", name="@", value=ip),
            DnsRecord(type="CNAME", name="www", value=cname),
        ]
    else:
        out.append(DnsRecord(type="CNAME", name=sub, value=cname))
    return out


# --- the panel ----------------------------------------------------------------------------------


def _status(
    settings: Settings,
    user: User,
    site: Site,
    records: list[DnsRecord] | None = None,
    problem: str | None = None,
    redirect: str | None = None,
) -> DomainStatus:
    reason = refusal(user)
    return DomainStatus(
        available=enabled(settings),
        allowed=reason is None,
        reason=reason,
        domain=site.custom_domain,
        status=site.domain_status if site.custom_domain else "none",  # type: ignore[arg-type]
        records=records or [],
        problem=problem,
        redirect=redirect,
    )


async def _set_status(db: AsyncSession, site: Site, status: str, settings: Settings) -> None:
    if site.domain_status == status:
        return
    site.domain_status = status
    await db.commit()
    await revalidate([host_tag(site.custom_domain or ""), site_tag(site.slug)], settings)


async def check(db: AsyncSession, site: Site, user: User, settings: Settings) -> DomainStatus:
    """Ask Vercel where the domain stands; pending ↔ live follows the answer."""
    if not enabled(settings) or not site.custom_domain:
        return _status(settings, user, site)
    name = site.custom_domain
    if site.domain_status == "pending" and _expired(site):
        await release(settings, name)
        site.custom_domain = site.domain_status = site.domain_claimed_at = None
        await db.commit()
        return _status(settings, user, site, problem=EXPIRED)
    try:  # the panel polls; past this, it shows the stored state without asking Vercel
        await limits.hit(db, f"domain-check:{site.id}", 240, limits.HOUR)
    except ApiError:
        return _status(settings, user, site, problem="Checked a lot just now. Wait a minute")
    try:
        info = await _call(settings, "GET", "/v9" + _project(settings, name))
        if not info.get("verified"):
            try:
                info = await _call(settings, "POST", "/v9" + _project(settings, name) + "/verify")
            except VercelError as exc:
                if exc.status == 0 or exc.status >= 500:
                    raise
        config = await _call(settings, "GET", f"/v6/domains/{quote(name, safe='')}/config")
    except VercelError as exc:
        if exc.status == 404:
            await _set_status(db, site, "pending", settings)
            return _status(
                settings,
                user,
                site,
                problem="Vercel no longer has this domain. Remove it and add it again",
            )
        log.warning("Vercel check of %s failed: %s", name, exc)
        return _status(
            settings, user, site, problem="Couldn't reach Vercel to check. Trying again shortly"
        )
    apex = info.get("apexName") == name
    problem = None
    if not info.get("verified"):
        problem = UNPROVEN
    elif config.get("misconfigured", True):
        problem = WAITING_DNS
    elif site.domain_status != "live" and not await _proven(name, site.domain_token):
        problem = NOT_PROVEN
    await _set_status(db, site, "pending" if problem else "live", settings)
    records = _records(name, info, config, site.domain_token or "")
    return _status(settings, user, site, records, problem, f"www.{name}" if apex else None)


def _expired(site: Site) -> bool:
    claimed = site.domain_claimed_at
    return claimed is not None and claimed < dt.datetime.now(dt.UTC) - EXPIRES


async def _expire(db: AsyncSession, settings: Settings, names: list[str]) -> None:
    """M1: release claims that never went live, the ones in the way first, a few per add (so
    squatted names free up and Vercel's project doesn't fill with dead domains)."""
    stale = (
        (
            await db.execute(
                select(Site)
                .where(
                    Site.domain_status == "pending",
                    Site.domain_claimed_at < dt.datetime.now(dt.UTC) - EXPIRES,
                )
                .order_by(Site.custom_domain.in_(names).desc(), Site.domain_claimed_at)
                .limit(5)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    for site in stale:
        await release(settings, site.custom_domain or "")
        site.custom_domain = site.domain_status = site.domain_claimed_at = None
    await db.commit()


async def owned_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    return (
        await db.execute(
            select(func.count())
            .select_from(Site)
            .join(SiteMember, (SiteMember.site_id == Site.id) & (SiteMember.role == "owner"))
            .where(SiteMember.user_id == user_id, Site.custom_domain.is_not(None))
        )
    ).scalar_one()


async def attach(
    db: AsyncSession, site: Site, user: User, raw: str, settings: Settings
) -> DomainStatus:
    if not enabled(settings):
        raise ApiError("unavailable", OFF)
    reason = refusal(user)
    if reason:
        raise ApiError("forbidden", reason)
    name = normalise(raw, settings)
    twin = name[4:] if name.startswith("www.") else f"www.{name}"
    await limits.hit(db, f"domain-add:{user.id}", 10, limits.HOUR)
    await _expire(db, settings, [name, twin])
    # M2: one owner's adds go one at a time (held until the claim below commits), so a second
    # add sees the first one's claim and count.
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())
    await db.refresh(site)
    if site.custom_domain:
        raise ApiError("conflict", "This site already has a domain. Remove it first")
    claimed = (
        await db.execute(
            select(func.count())
            .select_from(Site)
            .where(or_(Site.custom_domain == name, Site.custom_domain == twin))
        )
    ).scalar_one()
    if claimed:
        raise ApiError(
            "domain_taken", "Another Pagecraft site already uses that domain", status=409
        )
    if await owned_count(db, user.id) >= PER_OWNER:
        raise ApiError(
            "domain_limit",
            f"You can attach up to {PER_OWNER} domains across your sites",
            status=403,
        )

    # Claim first (the unique column wins any race), then ask Vercel; undo the claim if it says no.
    site.custom_domain, site.domain_status = name, "pending"
    site.domain_claimed_at = dt.datetime.now(dt.UTC)
    site.domain_token = site.domain_token or secrets.token_hex(16)
    await db.commit()
    try:
        try:
            info = await _call(settings, "POST", "/v10" + _project(settings), {"name": name})
        except VercelError as exc:
            if exc.status != 409:
                raise
            # Already on our project (an earlier remove half-failed) is fine; elsewhere isn't.
            try:
                info = await _call(settings, "GET", "/v9" + _project(settings, name))
            except VercelError:
                raise ApiError(
                    "domain_taken",
                    "That domain is attached to another Vercel project. Remove it there first",
                    status=409,
                ) from exc
        if info.get("apexName") == name:
            try:  # www → the apex; nice to have, so a failure here doesn't stop the domain
                await _call(
                    settings,
                    "POST",
                    "/v10" + _project(settings),
                    {"name": f"www.{name}", "redirect": name, "redirectStatusCode": 308},
                )
            except VercelError as exc:
                log.warning("www redirect for %s not added: %s", name, exc)
    except (ApiError, VercelError) as exc:
        site.custom_domain, site.domain_status = None, None
        await db.commit()
        if isinstance(exc, ApiError):
            raise
        log.warning("Vercel refused %s: %s", name, exc)
        if exc.status == 400:
            raise ApiError(
                "invalid_domain", "Vercel won't take that domain. Check the spelling", status=422
            ) from exc
        raise ApiError(
            "vercel_error", "Vercel didn't answer. Try again in a minute", status=502
        ) from exc
    return await check(db, site, user, settings)


async def detach(db: AsyncSession, site: Site, settings: Settings) -> None:
    """Remove from Vercel first: if that fails nothing changes and the owner tries again."""
    name = site.custom_domain
    if not name:
        return
    try:
        await _remove(settings, name)
    except VercelError as exc:
        log.warning("Vercel didn't remove %s: %s", name, exc)
        raise ApiError(
            "vercel_error", "Vercel didn't answer. Try again in a minute", status=502
        ) from exc
    site.custom_domain = site.domain_status = site.domain_claimed_at = None
    await db.commit()
    await revalidate([host_tag(name), site_tag(site.slug)], settings)


async def release(settings: Settings, name: str) -> None:
    """Site deleted: best effort. A domain left on Vercel serves no site and can be re-added."""
    if enabled(settings):
        try:
            await _remove(settings, name)
        except VercelError as exc:
            log.warning("Domain %s not removed from Vercel: %s", name, exc)


async def resolve(db: AsyncSession, host: str) -> str | None:
    """D2: the slug a live custom domain serves (host may carry a port), else None."""
    name = host.strip().lower().rsplit(":", 1)[0] if not host.startswith("[") else ""
    if not name or len(name) > 253:
        return None
    return (
        await db.execute(
            select(Site.slug).where(Site.custom_domain == name, Site.domain_status == "live")
        )
    ).scalar_one_or_none()
