"""v4 review fixes: a domain's Pagecraft ownership token (H1) and when it was claimed, so a
claim that never goes live expires (M1). Additive only, so the old code runs on the new schema.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sites", sa.Column("domain_token", sa.Text()))
    op.add_column("sites", sa.Column("domain_claimed_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("sites", "domain_claimed_at")
    op.drop_column("sites", "domain_token")
