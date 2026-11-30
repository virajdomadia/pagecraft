"""Own auth (04 §9): users + opaque cookie sessions. Enum-like columns are text + check
constraints (see the migration), so v3's plan change needs no `ALTER TYPE`."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedMixin, UuidMixin

PLANS = ("free", "pro")


class User(UuidMixin, CreatedMixin, Base):
    __tablename__ = "users"

    # Stored lower-cased (the app normalises) and unique: what citext would do, minus the
    # extension.
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)  # argon2id; null = cannot sign in
    name: Mapped[str] = mapped_column(Text, nullable=False)
    plan: Mapped[str] = mapped_column(Text, nullable=False, server_default="free")
    avatar_colour: Mapped[str] = mapped_column(Text, nullable=False, server_default="#4338CA")
    # The landing page's demo logins and the platform user: shared by every visitor.
    demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    # Email verification, only enforced while email is on (services/invites.py). Accounts from
    # before it existed were backfilled as verified.
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verify_token_hash: Mapped[str | None] = mapped_column(Text, unique=True)  # newest link only

    sessions: Mapped[list["Session"]] = relationship(back_populates="user")


class Session(UuidMixin, CreatedMixin, Base):
    __tablename__ = "sessions"
    __table_args__ = (Index("ix_sessions_user_id", "user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # sha256 hex of the cookie value; the raw token exists only in the cookie.
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped[User] = relationship(back_populates="sessions")


class RateHit(Base):
    """One counted request for `services/limits.py` (key = action + IP / email / user)."""

    __tablename__ = "rate_hits"
    __table_args__ = (Index("ix_rate_hits_key_at", "key", "at"), Index("ix_rate_hits_at", "at"))

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    key: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PasswordReset(CreatedMixin, Base):
    """A one-time, one-hour password-reset link (L4). Only the token's SHA-256 is stored."""

    __tablename__ = "password_resets"

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Subscription(UuidMixin, CreatedMixin, Base):
    """One Razorpay subscription (A1). Never overwritten, so a late webhook finds its row."""

    __tablename__ = "subscriptions"
    __table_args__ = (Index("ix_subscriptions_user_id", "user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    razorpay_subscription_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    short_url: Mapped[str] = mapped_column(Text, nullable=False)  # Razorpay's hosted checkout
    current_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # `created_at` of the newest webhook event applied: an older one arriving late is ignored.
    event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WebhookEvent(Base):
    """Razorpay deliveries already handled (`sha256:` of the signed body): a replay does
    nothing."""

    __tablename__ = "webhook_events"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class GithubConnection(CreatedMixin, Base):
    """A user's GitHub OAuth token (D3), AES-GCM encrypted (services/github.py). Disconnecting
    deletes the row."""

    __tablename__ = "github_connections"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    login: Mapped[str] = mapped_column(Text, nullable=False)
    token_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
