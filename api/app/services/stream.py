"""Live fan-out (04 §5) as Server-Sent Events over the Postgres update log.

The design picked Upstash Redis (`XREAD BLOCK`) for this; it was never created. Postgres is
already the durable log with a gap-free `seq` per site, so each open stream polls it instead:
one indexed read per tick while nothing changes, the new rows when something does.
shortcut: polling costs ~10 tiny queries/s per open stream while edits flow, 2/s while a
teammate is here but quiet, and one every ALONE_POLL s when nobody else is on the site (the
browser also drops the stream after 5 idle minutes, see useSiteDoc); move to Redis/LISTEN when a
site has more than a handful of simultaneous editors.

Each tick reads in one REPEATABLE READ transaction, so a compaction that lands mid-tick can't
leave a gap: if the reader is behind the snapshot it gets the snapshot itself (Yjs replay is
idempotent), then the tail. Every tick re-checks the member row and the session that opened the
stream, so a removed editor or a signed-out tab gets `gone`.
"""

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.models import Comment, Session, Site, SiteAwareness, SiteMember, SiteUpdate, User
from app.services.documents import b64
from app.services.presence import LIVE

POLL = 0.1  # seconds between reads: with the 100 ms autosave, edits show up in ~250 ms
IDLE_POLL = 0.5  # once nothing has changed for IDLE_AFTER seconds
IDLE_AFTER = 30.0
ALONE_POLL = 3.0  # no other user's tab is live on the site
PING = 20.0  # keep proxies from closing an idle stream
LIFETIME = 280.0  # under Vercel's 300 s maxDuration; the client reconnects with `from=`


def event(name: str, data: object, event_id: int | None = None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {name}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def _tick(
    engine: AsyncEngine,
    site_id: uuid.UUID,
    user_id: uuid.UUID,
    session: str,
    last: int,
    last_aw: int,
    last_cm: int,
) -> tuple[list[str], int, int, int, bool] | None:
    """New events since `last` (updates) / `last_aw` (presence fingerprint), the new cursors
    and whether another user's tab is live; None once the user is no longer a member or the
    session that opened the stream has ended."""
    on_site = (SiteAwareness.site_id == site_id, SiteAwareness.updated_at > func.now() - LIVE)
    # Sum of the live rows' revs: changes whenever any row is written, including one that took
    # its rev before another row's but committed after it (a max would miss that one).
    aw_rev = select(func.coalesce(func.sum(SiteAwareness.rev), 0)).where(*on_site)
    others = exists().where(
        *on_site, SiteAwareness.user_id != user_id, SiteAwareness.state.is_not(None)
    )
    # Comments are only ever added or resolved (A5), so this count grows by one per change.
    cm_rev = select(func.count() + func.count(Comment.resolved_at)).where(
        Comment.site_id == site_id
    )
    live = exists().where(
        Session.token_hash == session, Session.user_id == user_id, Session.expires_at > func.now()
    )
    async with engine.connect() as conn:
        conn = await conn.execution_options(isolation_level="REPEATABLE READ")
        async with conn.begin():
            row = (
                await conn.execute(
                    select(
                        Site.seq,
                        Site.snapshot_seq,
                        aw_rev.scalar_subquery(),
                        cm_rev.scalar_subquery(),
                        others,
                    )
                    .join(SiteMember, SiteMember.site_id == Site.id)
                    .where(Site.id == site_id, SiteMember.user_id == user_id, live)
                )
            ).first()
            if row is None:
                return None
            seq, snapshot_seq, rev, cm, company = row
            out: list[str] = []
            if rev != last_aw:
                out += await _presence(conn, site_id)
                last_aw = rev
            if cm != last_cm:
                out.append(event("comments", {"n": cm}))
                last_cm = cm
            if seq <= last:
                return out, last, last_aw, last_cm, company
            if last < snapshot_seq:  # compacted past the reader: send the snapshot first
                snapshot = (
                    await conn.execute(select(Site.snapshot).where(Site.id == site_id))
                ).scalar_one()
                out.append(
                    event(
                        "update",
                        {"seq": snapshot_seq, "author": None, "data": b64(snapshot)},
                        snapshot_seq,
                    )
                )
            rows = await conn.execute(
                select(SiteUpdate.seq, SiteUpdate.author_id, SiteUpdate.update)
                .where(SiteUpdate.site_id == site_id, SiteUpdate.seq > max(last, snapshot_seq))
                .order_by(SiteUpdate.seq)
            )
            for r_seq, author, update in rows:
                author_id = str(author) if author else None
                out.append(
                    event("update", {"seq": r_seq, "author": author_id, "data": b64(update)}, r_seq)
                )
            return out, seq, last_aw, last_cm, company


async def _presence(conn: AsyncConnection, site_id: uuid.UUID) -> list[str]:
    """Every live tab of the site (a handful): re-sending a row is harmless, the client keeps
    the latest per tab."""
    rows = await conn.execute(
        select(SiteAwareness.client_id, SiteAwareness.state, User.id, User.name, User.avatar_colour)
        .join(User, User.id == SiteAwareness.user_id)
        .where(
            SiteAwareness.site_id == site_id,
            SiteAwareness.updated_at > func.now() - LIVE,
        )
        .order_by(SiteAwareness.rev)
    )
    return [
        event(
            "aw",
            {
                "client": client,
                "user": {"id": str(uid), "name": name, "colour": colour},
                "state": state,
            },
        )
        for client, state, uid, name, colour in rows
    ]


async def events(
    engine: AsyncEngine, site_id: uuid.UUID, user_id: uuid.UUID, session: str, since: int
) -> AsyncIterator[str]:
    last, last_aw, last_cm = since, 0, -1  # -1: the first tick tells the tab the count
    started = pinged = changed = time.monotonic()
    yield event("hello", {"seq": last})
    while time.monotonic() - started < LIFETIME:
        result = await _tick(engine, site_id, user_id, session, last, last_aw, last_cm)
        if result is None:
            yield event("gone", {})
            return
        out, last, last_aw, last_cm, company = result
        for item in out:
            yield item
        now = time.monotonic()
        if any(item.startswith("id:") for item in out):  # an edit, not just a presence beat
            changed = now
        if now - pinged >= PING:
            pinged = now
            yield ": ping\n\n"
        if not company:  # nobody else to hear from: a joiner's first beat switches back
            await asyncio.sleep(ALONE_POLL)
        else:
            await asyncio.sleep(POLL if now - changed < IDLE_AFTER else IDLE_POLL)
