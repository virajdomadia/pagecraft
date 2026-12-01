"""v4 milestone 4.1: GitHub push (D3). Additive only, so the old code runs on the new schema.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "github_connections",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("login", sa.Text(), nullable=False),
        sa.Column("token_enc", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_github_connections"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_github_connections_user_id_users",
            ondelete="CASCADE",
        ),
    )
    op.add_column("sites", sa.Column("github_repo", sa.Text()))
    op.add_column(
        "sites", sa.Column("github_push", sa.Boolean(), server_default="false", nullable=False)
    )
    op.add_column("sites", sa.Column("github_last", postgresql.JSONB()))


def downgrade() -> None:
    op.drop_column("sites", "github_last")
    op.drop_column("sites", "github_push")
    op.drop_column("sites", "github_repo")
    op.drop_table("github_connections")
