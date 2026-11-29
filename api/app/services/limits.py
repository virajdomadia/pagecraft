"""Rate limits (M1) on a Postgres log — no extra service. Each key is counted under a
transaction-scoped advisory lock, so a burst of parallel requests can't all slip under a cap
(that matters for the ones that cost money, like AI copy)."""

import datetime as dt
import hmac

from fastapi import Request
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ApiError
from app.models import RateHit

KEEP = dt.timedelta(days=2)  # longer than any window below
DAY = dt.timedelta(days=1)
HOUR = dt.timedelta(hours=1)
QUARTER = dt.timedelta(minutes=15)
MINUTE = dt.timedelta(minutes=1)
TOO_MANY = "Too many attempts. Wait a few minutes and try again"


def client_ip(request: Request) -> str:
    """The visitor's address. Browsers reach us through web's `/api/*` rewrite, so our own
    `x-forwarded-for` is Vercel's proxy; web's middleware forwards the visitor's `x-real-ip`,
    trusted only with the shared PROXY_SECRET (the Frontrow recipe)."""
    secret = request.app.state.settings.proxy_secret
    visitor = request.headers.get("x-pagecraft-client-ip")
    proof = request.headers.get("x-pagecraft-proxy", "")
    if secret and visitor and hmac.compare_digest(proof, secret.get_secret_value()):
        return visitor.strip()
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


async def hit(
    db: AsyncSession, key: str, limit: int, per: dt.timedelta, message: str = TOO_MANY
) -> None:
    """Count one `key` request; 429 (`message`) once `limit` were counted in the last `per`."""
    now = dt.datetime.now(dt.UTC)
    # Held until this transaction ends: the commit below, or the request's own end on a 429.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))
    await db.execute(delete(RateHit).where(RateHit.at < now - KEEP))
    count = (
        await db.execute(select(func.count()).where(RateHit.key == key, RateHit.at > now - per))
    ).scalar_one()
    if count >= limit:
        raise ApiError("rate_limited", message)
    db.add(RateHit(key=key, at=now))
    await db.commit()
