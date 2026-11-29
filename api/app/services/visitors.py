"""What a published page sends back: contact-form messages (A2) and page views (A3).

A message stores only what the sender typed. A view is one row per site, India day and visitor,
where the visitor is an HMAC (keyed with PROXY_SECRET) of site + day + address + browser (no
cookie), so one person reloading counts once a day and the table can't be tested for guesses of
an address. A site counts at most VIEWS_PER_SITE_PER_DAY visitors a day, so a script spinning
its User-Agent can't grow the table. Views older than RETAIN_DAYS are deleted as new ones arrive.
"""

import datetime as dt
import hashlib
import hmac
import uuid
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import ApiError
from app.models import PageView, Site, SiteMember, Submission, User
from app.services import email, limits

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))  # "a day" is an Indian day
WINDOW = 30  # days on the dashboard sparkline
SITE_MESSAGES_PER_DAY = 100  # one site can't fill the database, whoever sends
IP_MESSAGES_PER_DAY = 10  # one sender can't use up the site's day
OWNER_MAILS_PER_DAY = 20
RETAIN_DAYS = 90
VIEWS_PER_MINUTE = 60  # per address: page loads, not a counter anyone can spin
VIEWS_PER_SITE_PER_DAY = 5000  # rows a site can add in a day, whoever sends them


def today() -> dt.date:
    return dt.datetime.now(IST).date()


def _hash(*parts: object) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()


def visitor_hash(settings: Settings, *parts: object) -> str:
    key = settings.proxy_secret.get_secret_value() if settings.proxy_secret else ""
    return hmac.new(key.encode(), "|".join(map(str, parts)).encode(), hashlib.sha256).hexdigest()


def has_form(content: dict[str, Any]) -> bool:
    return any(
        s.get("type") == "contact" and s.get("props", {}).get("form") is True
        for s in content.get("sections", [])
    )


async def submit(db: AsyncSession, site: Site, data: dict[str, str], ip: str) -> str | None:
    """Stores one message; → the owner's address when they may be emailed about it (a real,
    verified account)."""
    await limits.hit(
        db,
        f"submit-ip:{site.id}:{ip}",
        IP_MESSAGES_PER_DAY,
        limits.DAY,
        "You've sent this site a lot of messages today. Try again tomorrow",
    )
    await limits.hit(
        db,
        f"submit-site:{site.id}",
        SITE_MESSAGES_PER_DAY,
        limits.DAY,
        "This form isn't taking more messages today. Try again tomorrow",
    )
    db.add(Submission(site_id=site.id, data=data))
    await db.commit()
    owner = (
        await db.execute(
            select(User)
            .join(SiteMember, SiteMember.user_id == User.id)
            .where(SiteMember.site_id == site.id, SiteMember.role == "owner")
        )
    ).scalar_one_or_none()
    return owner.email if owner and not owner.demo and owner.email_verified_at else None


async def may_mail_owner(db: AsyncSession, settings: Settings, to: str) -> bool:
    """Only through the existing SMTP path, only while it's on, and a few a day: the inbox has
    every message anyway."""
    if not email.enabled(settings):
        return False
    try:
        await limits.hit(db, f"submit-mail:{to}", OWNER_MAILS_PER_DAY, limits.DAY)
    except ApiError:
        return False
    return True


async def mail_owner(settings: Settings, site_name: str, to: str, data: dict[str, str]) -> None:
    await email.send(
        settings,
        to,
        f"New message on {site_name[:60]}",
        f"Someone used the contact form on {site_name}.\n\n"
        f"Name: {data['name']}\nEmail: {data['email']}\n\n{data['message']}\n\n"
        "Reply to them at the address above. All messages are in your Pagecraft inbox.\n",
    )


async def inbox(db: AsyncSession, site_id: uuid.UUID) -> list[Submission]:
    rows = await db.execute(
        select(Submission)
        .where(Submission.site_id == site_id)
        .order_by(Submission.created_at.desc())
        .limit(200)
    )
    return list(rows.scalars())


async def mark_read(db: AsyncSession, site_id: uuid.UUID, up_to: dt.datetime) -> None:
    """Only what the owner was shown: a message that lands meanwhile stays new."""
    await db.execute(
        update(Submission)
        .where(
            Submission.site_id == site_id,
            Submission.read_at.is_(None),
            Submission.created_at <= up_to,
        )
        .values(read_at=func.now())
    )
    await db.commit()


async def view(
    db: AsyncSession, settings: Settings, site_id: uuid.UUID, ip: str, agent: str
) -> None:
    await limits.hit(db, f"view:{ip}", VIEWS_PER_MINUTE, limits.MINUTE)
    day = today()
    counted = await db.scalar(
        select(func.count()).where(PageView.site_id == site_id, PageView.day == day)
    )
    if (counted or 0) >= VIEWS_PER_SITE_PER_DAY:
        return
    await db.execute(
        delete(PageView).where(
            PageView.site_id == site_id, PageView.day < day - dt.timedelta(days=RETAIN_DAYS)
        )
    )
    await db.execute(
        insert(PageView)
        .values(
            site_id=site_id, day=day, visitor_hash=visitor_hash(settings, site_id, day, ip, agent)
        )
        .on_conflict_do_nothing()
    )
    await db.commit()


async def stats(
    db: AsyncSession, site_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, list[int]]]:
    """Per site: (unread messages, views per day for the last WINDOW days, oldest first)."""
    if not site_ids:
        return {}
    first = today() - dt.timedelta(days=WINDOW - 1)
    out = {sid: (0, [0] * WINDOW) for sid in site_ids}
    unread = await db.execute(
        select(Submission.site_id, func.count())
        .where(Submission.site_id.in_(site_ids), Submission.read_at.is_(None))
        .group_by(Submission.site_id)
    )
    for sid, n in unread:
        out[sid] = (n, out[sid][1])
    views = await db.execute(
        select(PageView.site_id, PageView.day, func.count())
        .where(PageView.site_id.in_(site_ids), PageView.day >= first)
        .group_by(PageView.site_id, PageView.day)
    )
    for sid, day, n in views:
        index = (day - first).days
        if 0 <= index < WINDOW:
            out[sid][1][index] = n
    return out


def demo_extras(site_id: uuid.UUID) -> list[object]:
    """Rows that make a fresh demo sandbox look lived-in: three messages (one read) and two
    weeks of visits, so the inbox and the sparkline have something to show on first look."""
    now = dt.datetime.now(dt.UTC)
    messages = [
        (
            "Kavya Rao",
            "kavya@example.in",
            "Hi! Do you take orders for 40 filter coffees for an office breakfast this "
            "Saturday? We're near Indiranagar metro.",
            3,
        ),
        (
            "Imran Sheikh",
            "imran@example.in",
            "Is the ghee podi idli available all day or only in the morning?",
            20,
        ),
        (
            "Lakshmi Menon",
            "lakshmi@example.in",
            "Lovely place. Could we book the corner table for six on Sunday at 9 am for my "
            "mother's birthday?",
            50,
        ),
    ]
    rows: list[object] = [
        Submission(
            site_id=site_id,
            data={"name": name, "email": address, "message": text},
            created_at=now - dt.timedelta(hours=hours),
            read_at=now if hours > 40 else None,
        )
        for name, address, text, hours in messages
    ]
    day = today()
    pattern = (3, 5, 4, 6, 8, 7, 5, 9, 11, 8, 12, 14, 10, 16)  # a site finding its feet
    for back, count in enumerate(reversed(pattern)):
        d = day - dt.timedelta(days=back)
        rows += [PageView(site_id=site_id, day=d, visitor_hash=_hash(d, i)) for i in range(count)]
    return rows
