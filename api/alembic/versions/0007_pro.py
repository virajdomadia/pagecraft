"""v3 milestone 3.0: Razorpay subscriptions + handled webhook event ids (A1), contact-form
submissions (A2) and per-visitor-per-day page views (A3).

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def _ts(name: str, nullable: bool = True, now: bool = False) -> sa.Column:
    default = sa.text("now()") if now else None
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, server_default=default)


def _site_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["site_id"], ["sites.id"], name=f"fk_{table}_site_id_sites", ondelete="CASCADE"
    )


def upgrade() -> None:
    op.create_table(
        "subscriptions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("razorpay_subscription_id", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("short_url", sa.Text(), nullable=False),
        _ts("current_end"),
        _ts("event_at"),
        _ts("created_at", nullable=False, now=True),
        sa.PrimaryKeyConstraint("id", name="pk_subscriptions"),
        sa.UniqueConstraint(
            "razorpay_subscription_id", name="uq_subscriptions_razorpay_subscription_id"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_subscriptions_user_id_users", ondelete="CASCADE"
        ),
    )
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])
    op.create_table(
        "webhook_events",
        sa.Column("id", sa.Text(), nullable=False),
        _ts("received_at", nullable=False, now=True),
        sa.PrimaryKeyConstraint("id", name="pk_webhook_events"),
    )
    op.create_table(
        "submissions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("site_id", UUID, nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        _ts("read_at"),
        _ts("created_at", nullable=False, now=True),
        sa.PrimaryKeyConstraint("id", name="pk_submissions"),
        _site_fk("submissions"),
    )
    op.create_index("ix_submissions_site_id_created_at", "submissions", ["site_id", "created_at"])
    op.create_table(
        "page_views",
        sa.Column("site_id", UUID, nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("visitor_hash", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("site_id", "day", "visitor_hash", name="pk_page_views"),
        _site_fk("page_views"),
    )


def downgrade() -> None:
    op.drop_table("page_views")
    op.drop_table("submissions")
    op.drop_table("webhook_events")
    op.drop_table("subscriptions")
