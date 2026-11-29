"""Email verification (29 Nov): `users.email_verified_at` + the newest link's token hash.
Every account that exists now is backfilled as verified.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("verify_token_hash", sa.Text()))
    op.create_unique_constraint("uq_users_verify_token_hash", "users", ["verify_token_hash"])
    op.execute("update users set email_verified_at = now()")


def downgrade() -> None:
    op.drop_constraint("uq_users_verify_token_hash", "users")
    op.drop_column("users", "verify_token_hash")
    op.drop_column("users", "email_verified_at")
