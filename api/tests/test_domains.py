"""Milestone 4.0, D1 + D2: custom domains. The Vercel Domains API is mocked with
httpx.MockTransport (no token or real call ever leaves a test): pending → verified → live,
misconfigured DNS, removal, API errors, the takeover and abuse rules, and host resolution."""

import asyncio
import json
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ApiError
from app.routers import sites as sites_router
from app.services import domains
from tests.settings import make_settings
from tests.test_invites import PW, sign_up

pytestmark = pytest.mark.db

TOKEN = "vercel-test-token"


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    return {"vercel_domains_token": TOKEN, "vercel_domains_team_id": "team_pc"}


class FakeVercel:
    """Just enough of api.vercel.com for one project: add / get / verify / remove a project
    domain, and a domain's DNS config. `foreign` domains need the TXT proof first (they're set
    up in another Vercel account); `dns_ok` ones point at Vercel; `other_project` ones are
    attached to someone else's project; `fail` makes every call a 500."""

    def __init__(self) -> None:
        self.domains: dict[str, dict[str, Any]] = {}
        self.foreign: set[str] = set()
        self.txt_ok: set[str] = set()
        self.dns_ok: set[str] = set()
        self.other_project: set[str] = set()
        self.fail = False
        self.calls: list[tuple[str, str]] = []
        self.txt: dict[str, str] = {}  # public DNS: `_pagecraft.<domain>` → its TXT value

    @staticmethod
    def apex(name: str) -> str:
        return ".".join(name.split(".")[-2:])

    def record(self, name: str) -> dict[str, Any]:
        d = self.domains[name]
        verified = name not in self.foreign or name in self.txt_ok
        out = {**d, "verified": verified}
        if not verified:
            out["verification"] = [
                {
                    "type": "TXT",
                    "domain": f"_vercel.{self.apex(name)}",
                    "value": f"vc-domain-verify={name},abc",
                    "reason": "pending_domain_verification",
                }
            ]
        return out

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if req.url.host == "cloudflare-dns.com":  # DNS over HTTPS, for the ownership TXT
            name = req.url.params["name"]
            answer = [{"name": name, "type": 16, "data": f'"{self.txt.get(name)}"'}]
            return httpx.Response(200, json={"Answer": answer if name in self.txt else []})
        self.calls.append((req.method, req.url.path))
        assert req.url.host == "api.vercel.com"
        assert req.headers["authorization"] == f"Bearer {TOKEN}"
        assert req.url.params.get("teamId") == "team_pc"
        if self.fail:
            return httpx.Response(500, json={"error": {"code": "internal", "message": "boom"}})
        path = req.url.path
        missing = httpx.Response(
            404, json={"error": {"code": "not_found", "message": "Domain not found"}}
        )
        if req.method == "POST" and path == "/v10/projects/pagecraft/domains":
            body = json.loads(req.content)
            name = body["name"]
            if name in self.other_project:
                return httpx.Response(
                    409, json={"error": {"code": "domain_already_in_use", "message": "in use"}}
                )
            self.domains[name] = {
                "name": name,
                "apexName": self.apex(name),
                "redirect": body.get("redirect"),
            }
            return httpx.Response(200, json=self.record(name))
        prefix = "/v9/projects/pagecraft/domains/"
        if path.startswith(prefix):
            name, _, action = path[len(prefix) :].partition("/")
            if name not in self.domains:
                return missing
            if req.method == "GET":
                return httpx.Response(200, json=self.record(name))
            if req.method == "POST" and action == "verify":
                if not self.record(name)["verified"]:
                    return httpx.Response(
                        400,
                        json={
                            "error": {"code": "missing_txt_record", "message": "TXT record missing"}
                        },
                    )
                return httpx.Response(200, json=self.record(name))
            if req.method == "DELETE":
                del self.domains[name]
                return httpx.Response(200, json={})
        if req.method == "GET" and path.startswith("/v6/domains/") and path.endswith("/config"):
            name = path.split("/")[3]
            return httpx.Response(
                200,
                json={
                    "misconfigured": name not in self.dns_ok,
                    "recommendedIPv4": [{"rank": 1, "value": ["76.76.21.21"]}],
                    "recommendedCNAME": [{"rank": 1, "value": "cname.vercel-dns.com."}],
                },
            )
        return httpx.Response(599)


@pytest.fixture
def vercel(monkeypatch: pytest.MonkeyPatch) -> FakeVercel:
    fake = FakeVercel()
    monkeypatch.setattr(domains, "TRANSPORT", httpx.MockTransport(fake))
    return fake


@pytest.fixture
def revalidated(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []

    async def record(tags: list[str], _settings: Any, **_: Any) -> bool:
        seen.extend(tags)
        return True

    monkeypatch.setattr(domains, "revalidate", record)
    monkeypatch.setattr(sites_router, "revalidate", record)
    return seen


def prove(vercel: FakeVercel, domain: str, out: dict[str, Any]) -> None:
    """The owner adds the Pagecraft TXT record the panel shows."""
    rec = next(r for r in out["records"] if r["name"].startswith("_pagecraft"))
    vercel.txt[f"_pagecraft.{domain}"] = rec["value"]


async def live(client: AsyncClient, vercel: FakeVercel, sid: str, domain: str) -> dict[str, Any]:
    vercel.dns_ok.add(domain)
    res = await client.post(f"/sites/{sid}/domain", json={"domain": domain})
    assert res.status_code == 200, res.text
    prove(vercel, domain, res.json())
    out = (await client.get(f"/sites/{sid}/domain")).json()
    assert out["status"] == "live", out
    return out


async def cafe(client: AsyncClient, address: str = "asha@example.in") -> str:
    await sign_up(client, address)
    name = f"Chai {address.split('@')[0].title()}"
    res = await client.post("/sites", json={"name": name, "template": "cafe"})
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def published_cafe(client: AsyncClient, address: str = "asha@example.in") -> str:
    sid = await cafe(client, address)
    res = await client.post(
        f"/sites/{sid}/publish",
        json={
            "slug": f"chai-{address[:4]}",
            "seo": {"title": "", "description": "", "og_image": ""},
        },
    )
    assert res.status_code == 200, res.text
    return sid


# --- validation --------------------------------------------------------------------------------


def test_hostnames_are_normalised_and_validated_strictly() -> None:
    s = make_settings(
        site_host="pagecraft.virajdomadia.com", web_url="https://pagecraft.virajdomadia.com"
    )
    assert domains.normalise("  KaapiCorner.IN. ", s) == "kaapicorner.in"
    assert domains.normalise("Kaapi-Café.in", s) == "xn--kaapi-caf-j4a.in"  # punycode
    assert domains.normalise("shop.kaapi.co.in", s) == "shop.kaapi.co.in"
    for bad in [
        "",
        "localhost",
        "kaapi",  # one label
        "1.2.3.4",  # an IP
        "[::1]",
        "https://kaapi.in",
        "kaapi.in/menu",
        "kaapi.in:8080",
        "kaapi corner.in",
        "_dmarc.kaapi.in",
        "-kaapi.in",
        "kaapi-.in",
        "a" * 64 + ".in",
        ".".join(["abcdefghij"] * 25) + ".in",  # > 253
        "virajdomadia.com",
        "blog.virajdomadia.com",
        "kaapi.pagecraft.virajdomadia.com",
        "my-app.vercel.app",
        "kaapi.vercel.com",
        "kaapi.test",
        "kaapi.local",
    ]:
        with pytest.raises(ApiError) as err:
            domains.normalise(bad, s)
        assert err.value.code == "invalid_domain", bad
    # The one exception Viraj sets to try it end to end on his own domain.
    s2 = make_settings(domain_test_host="kaapi-test.virajdomadia.com")
    assert domains.normalise("kaapi-test.virajdomadia.com", s2) == "kaapi-test.virajdomadia.com"


# --- off until switched on ---------------------------------------------------------------------


@pytest.mark.parametrize("settings_overrides", [{}])
async def test_custom_domains_are_off_without_a_token(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel
) -> None:
    sid = await cafe(db_client)
    res = await db_client.get(f"/sites/{sid}/domain")
    assert res.status_code == 200, res.text
    assert res.json()["available"] is False and res.json()["domain"] is None
    res = await db_client.post(f"/sites/{sid}/domain", json={"domain": "kaapicorner.in"})
    assert res.status_code == 503
    assert (await db_client.delete(f"/sites/{sid}/domain")).status_code == 503
    assert vercel.calls == []


# --- D1: pending → verified → live -------------------------------------------------------------


async def test_a_domain_goes_pending_verified_live(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel, revalidated: list[str]
) -> None:
    sid = await published_cafe(db_client)
    vercel.foreign.add("kaapicorner.in")  # also set up in another Vercel account

    res = await db_client.post(f"/sites/{sid}/domain", json={"domain": "KaapiCorner.in"})
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["available"] and out["allowed"] and out["domain"] == "kaapicorner.in"
    assert out["status"] == "pending" and out["redirect"] == "www.kaapicorner.in"
    kinds = {(r["type"], r["name"]) for r in out["records"]}
    assert ("TXT", "_pagecraft") in kinds  # H1: proof for Pagecraft, per site
    assert ("TXT", "_vercel") in kinds  # prove it's yours (name relative to the domain)
    assert ("A", "@") in kinds and ("CNAME", "www") in kinds
    assert {"type": "A", "name": "@", "value": "76.76.21.21"} in out["records"]
    assert "TXT" in out["problem"]
    # www redirects to the apex, set up in Vercel alongside it.
    assert vercel.domains["www.kaapicorner.in"]["redirect"] == "kaapicorner.in"

    # The host doesn't resolve while pending: nobody gets the page before it's verified.
    assert (await db_client.get("/public/hosts/kaapicorner.in")).json() == {"slug": None}

    vercel.txt_ok.add("kaapicorner.in")  # verified, but DNS doesn't point at Vercel yet
    out = (await db_client.get(f"/sites/{sid}/domain")).json()
    assert out["status"] == "pending" and "DNS" in out["problem"]
    assert all(r["name"] != "_vercel" for r in out["records"])

    vercel.dns_ok.add("kaapicorner.in")  # pointed at us, but not proven to Pagecraft yet
    out = (await db_client.get(f"/sites/{sid}/domain")).json()
    assert out["status"] == "pending" and "_pagecraft" in out["problem"]
    assert (await db_client.get("/public/hosts/kaapicorner.in")).json() == {"slug": None}

    vercel.txt["_pagecraft.kaapicorner.in"] = "pagecraft-verify=wrong"
    assert (await db_client.get(f"/sites/{sid}/domain")).json()["status"] == "pending"
    prove(vercel, "kaapicorner.in", out)
    out = (await db_client.get(f"/sites/{sid}/domain")).json()
    assert out["status"] == "live" and out["problem"] is None
    assert "host:kaapicorner.in" in revalidated and any(t.startswith("site:") for t in revalidated)

    res = await db_client.get("/public/hosts/KaapiCorner.in:443")
    assert res.json() == {"slug": "chai-asha"}
    # Canonical + OG prefer the domain once it's live.
    assert (await db_client.get("/public/sites/chai-asha")).json()[
        "custom_domain"
    ] == "kaapicorner.in"


async def test_a_subdomain_gets_a_cname_and_no_www(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel, revalidated: list[str]
) -> None:
    sid = await cafe(db_client)
    out = (
        await db_client.post(f"/sites/{sid}/domain", json={"domain": "menu.kaapicorner.in"})
    ).json()
    assert out["status"] == "pending" and out["redirect"] is None
    assert out["records"][1:] == [
        {"type": "CNAME", "name": "menu", "value": "cname.vercel-dns.com"}
    ]
    assert out["records"][0]["type"] == "TXT" and out["records"][0]["name"] == "_pagecraft.menu"
    assert "www.menu.kaapicorner.in" not in vercel.domains


# --- D2: host resolution -----------------------------------------------------------------------


async def test_host_resolution(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel, revalidated: list[str]
) -> None:
    res = await db_client.get("/public/hosts/nobody-has-this.in")
    assert res.status_code == 200 and res.json() == {"slug": None}
    # M5: never cached at the API's edge (web's tagged cache is the one a change can drop).
    assert res.headers["cache-control"] == "no-store"
    assert (await db_client.get("/public/hosts/not a host")).json() == {"slug": None}

    sid = await published_cafe(db_client)
    await live(db_client, vercel, sid, "kaapicorner.in")
    res = await db_client.get("/public/hosts/kaapicorner.in")
    assert res.json() == {"slug": "chai-asha"} and res.headers["cache-control"] == "no-store"
    assert (await db_client.get("/public/hosts/www.kaapicorner.in")).json() == {"slug": None}

    # A new address: the host now maps to it, and its cached answer is dropped.
    revalidated.clear()
    res = await db_client.patch(f"/sites/{sid}", json={"slug": "chai-corner-in"})
    assert res.status_code == 200, res.text
    assert "host:kaapicorner.in" in revalidated
    assert (await db_client.get("/public/hosts/kaapicorner.in")).json() == {
        "slug": "chai-corner-in"
    }


# --- removal and errors ------------------------------------------------------------------------


async def test_removing_a_domain(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel, revalidated: list[str]
) -> None:
    sid = await published_cafe(db_client)
    await live(db_client, vercel, sid, "kaapicorner.in")
    revalidated.clear()

    assert (await db_client.delete(f"/sites/{sid}/domain")).status_code == 204
    assert vercel.domains == {}  # the domain and its www redirect
    assert "host:kaapicorner.in" in revalidated
    assert (await db_client.get("/public/hosts/kaapicorner.in")).json() == {"slug": None}
    out = (await db_client.get(f"/sites/{sid}/domain")).json()
    assert out["domain"] is None and out["status"] == "none"
    assert (await db_client.get("/public/sites/chai-asha")).json()["custom_domain"] is None

    # Already gone from Vercel (removed by hand): removing still works.
    await db_client.post(f"/sites/{sid}/domain", json={"domain": "kaapicorner.in"})
    vercel.domains.clear()
    assert (await db_client.delete(f"/sites/{sid}/domain")).status_code == 204


async def test_vercel_errors(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel, revalidated: list[str]
) -> None:
    sid = await published_cafe(db_client)

    vercel.fail = True
    res = await db_client.post(f"/sites/{sid}/domain", json={"domain": "kaapicorner.in"})
    assert res.status_code == 502 and res.json()["error"]["code"] == "vercel_error"
    assert (await db_client.get(f"/sites/{sid}/domain")).json()["domain"] is None  # nothing kept

    vercel.fail = False
    vercel.other_project.add("taken-elsewhere.in")
    res = await db_client.post(f"/sites/{sid}/domain", json={"domain": "taken-elsewhere.in"})
    assert res.status_code == 409 and "another Vercel project" in res.json()["error"]["message"]
    assert (await db_client.get(f"/sites/{sid}/domain")).json()["domain"] is None

    await live(db_client, vercel, sid, "kaapicorner.in")

    # Vercel down while checking: keep the last known state and say so.
    vercel.fail = True
    out = (await db_client.get(f"/sites/{sid}/domain")).json()
    assert out["status"] == "live" and "Vercel" in out["problem"]
    assert (await db_client.get("/public/hosts/kaapicorner.in")).json() == {"slug": "chai-asha"}

    # …and while removing: nothing changes, try again.
    res = await db_client.delete(f"/sites/{sid}/domain")
    assert res.status_code == 502
    vercel.fail = False
    assert (await db_client.get(f"/sites/{sid}/domain")).json()["domain"] == "kaapicorner.in"

    # Removed in Vercel by hand: the panel says so and the host stops resolving.
    vercel.domains.clear()
    out = (await db_client.get(f"/sites/{sid}/domain")).json()
    assert out["status"] == "pending" and "Remove it and add it again" in out["problem"]
    assert (await db_client.get("/public/hosts/kaapicorner.in")).json() == {"slug": None}


# --- takeover and abuse ------------------------------------------------------------------------


async def test_a_claimed_domain_is_refused_and_limits_hold(
    db_client: AsyncClient,
    seeded: AsyncSession,
    vercel: FakeVercel,
    revalidated: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asha = await cafe(db_client)
    assert (
        await db_client.post(f"/sites/{asha}/domain", json={"domain": "kaapicorner.in"})
    ).status_code == 200
    # One per site.
    res = await db_client.post(f"/sites/{asha}/domain", json={"domain": "other.in"})
    assert res.status_code == 409

    ravi = await cafe(db_client, "ravi@example.in")
    vercel.calls.clear()
    for taken in ("kaapicorner.in", "KAAPICORNER.IN", "www.kaapicorner.in"):
        res = await db_client.post(f"/sites/{ravi}/domain", json={"domain": taken})
        assert res.status_code == 409 and res.json()["error"]["code"] == "domain_taken", taken
    assert vercel.calls == []  # refused before Vercel is ever asked

    # A few per owner (2 here, so the free plan's 3 sites can reach the cap).
    monkeypatch.setattr(domains, "PER_OWNER", 2)
    more = [
        (await db_client.post("/sites", json={"name": f"Shop {i}", "template": "cafe"})).json()[
            "id"
        ]
        for i in range(2)
    ]
    for i, sid in enumerate([ravi, more[0]]):
        res = await db_client.post(f"/sites/{sid}/domain", json={"domain": f"shop{i}.in"})
        assert res.status_code == 200, res.text
    res = await db_client.post(f"/sites/{more[1]}/domain", json={"domain": "shop2.in"})
    assert res.status_code == 403 and res.json()["error"]["code"] == "domain_limit"


async def test_the_gate(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel, revalidated: list[str]
) -> None:
    # A demo sandbox can't attach a domain (anyone could point one at us).
    me = (await db_client.post("/auth/demo", json={"as": "creator"})).json()
    assert me["demo"]
    sid = (await db_client.get("/sites")).json()["sites"][0]["id"]
    out = (await db_client.get(f"/sites/{sid}/domain")).json()
    assert out["available"] is True and out["allowed"] is False and "account" in out["reason"]
    res = await db_client.post(f"/sites/{sid}/domain", json={"domain": "kaapicorner.in"})
    assert res.status_code == 403
    assert vercel.calls == []

    # An editor isn't the owner.
    owner_site = await cafe(db_client, "asha@example.in")
    await sign_up(db_client, "ravi@example.in", "Ravi")
    assert (await db_client.get(f"/sites/{owner_site}/domain")).status_code == 404


async def test_deleting_a_site_releases_its_domain(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel, revalidated: list[str]
) -> None:
    sid = await published_cafe(db_client)
    await live(db_client, vercel, sid, "kaapicorner.in")
    assert (await db_client.delete(f"/sites/{sid}")).status_code == 204
    assert vercel.domains == {}
    assert "host:kaapicorner.in" in revalidated
    # Free for someone else now.
    other = await cafe(db_client, "ravi@example.in")
    assert (
        await db_client.post(f"/sites/{other}/domain", json={"domain": "kaapicorner.in"})
    ).status_code == 200


async def test_a_released_domain_needs_pagecraft_proof_from_the_next_claimant(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel, revalidated: list[str]
) -> None:
    """H1: Vercel's `verified` is no proof inside our own team, and a removed domain's DNS
    still points at us. The next claimant needs their own `_pagecraft` TXT record."""
    sid = await published_cafe(db_client, "asha@example.in")
    asha = await live(db_client, vercel, sid, "kaapicorner.in")
    assert (await db_client.delete(f"/sites/{sid}/domain")).status_code == 204

    other = await published_cafe(db_client, "mallory@example.in")
    res = await db_client.post(f"/sites/{other}/domain", json={"domain": "kaapicorner.in"})
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["status"] == "pending" and "_pagecraft" in out["problem"]
    mine = next(r for r in out["records"] if r["name"] == "_pagecraft")
    theirs = next(r for r in asha["records"] if r["name"] == "_pagecraft")
    assert mine["value"] != theirs["value"]  # Asha's old record proves nothing for Mallory
    assert (await db_client.get(f"/sites/{other}/domain")).json()["status"] == "pending"
    assert (await db_client.get("/public/hosts/kaapicorner.in")).json() == {"slug": None}


async def test_a_stale_pending_claim_expires(
    db_client: AsyncClient,
    seeded: AsyncSession,
    db: AsyncSession,
    vercel: FakeVercel,
    revalidated: list[str],
) -> None:
    """M1: a claim that never went live is released (here and on Vercel) after a few days."""
    squat = await cafe(db_client, "mallory@example.in")
    res = await db_client.post(f"/sites/{squat}/domain", json={"domain": "kaapicorner.in"})
    assert res.json()["status"] == "pending"
    real = await cafe(db_client, "asha@example.in")
    res = await db_client.post(f"/sites/{real}/domain", json={"domain": "kaapicorner.in"})
    assert res.status_code == 409  # still fresh

    await db.execute(
        text("update sites set domain_claimed_at = now() - interval '4 days' where id = :id"),
        {"id": squat},
    )
    await db.commit()
    vercel.calls.clear()
    res = await db_client.post(f"/sites/{real}/domain", json={"domain": "www.kaapicorner.in"})
    assert res.status_code == 200, res.text
    assert ("DELETE", "/v9/projects/pagecraft/domains/kaapicorner.in") in vercel.calls
    assert "kaapicorner.in" not in vercel.domains
    db_client.cookies.clear()
    await db_client.post("/auth/sign-in", json={"email": "mallory@example.in", "password": PW})
    out = (await db_client.get(f"/sites/{squat}/domain")).json()
    assert out["domain"] is None and out["status"] == "none"


async def test_two_adds_at_once_never_orphan_a_domain(
    db_client: AsyncClient, seeded: AsyncSession, vercel: FakeVercel, revalidated: list[str]
) -> None:
    """M2: the owner's row is locked, so the second add sees the first one's claim."""
    sid = await cafe(db_client)
    a, b = await asyncio.gather(
        db_client.post(f"/sites/{sid}/domain", json={"domain": "one-kaapi.in"}),
        db_client.post(f"/sites/{sid}/domain", json={"domain": "two-kaapi.in"}),
    )
    assert sorted([a.status_code, b.status_code]) == [200, 409], (a.text, b.text)
    got = (await db_client.get(f"/sites/{sid}/domain")).json()["domain"]
    assert {d for d in vercel.domains if not d.startswith("www.")} == {got}
