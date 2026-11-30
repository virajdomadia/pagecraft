"""v4 milestone 4.0: custom domains (D1). Additive only, so the old code runs on the new schema.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sites", sa.Column("custom_domain", sa.Text()))
    op.add_column("sites", sa.Column("domain_status", sa.Text()))
    # One site per domain: the claim itself is the lock against a second site taking it.
    op.create_unique_constraint("uq_sites_custom_domain", "sites", ["custom_domain"])


def downgrade() -> None:
    op.drop_constraint("uq_sites_custom_domain", "sites", type_="unique")
    op.drop_column("sites", "domain_status")
    op.drop_column("sites", "custom_domain")
