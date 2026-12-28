"""dossiers d'étude et compte consultant

Revision ID: p7b1
Revises: p7a1
Create Date: 2026-12-27 23:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "p7b1"
down_revision: str | None = "p7a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_consultant", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="core",
    )
    now = sa.text("now()")
    op.create_table(
        "study_dossiers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("member_user_id", sa.Uuid(), nullable=False),
        sa.Column("contact", sa.String(length=200), nullable=True),
        sa.Column("objective", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="open", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["org_id"], ["core.organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["core.users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_user_id"], ["core.users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("member_user_id"),
        schema="core",
    )
    op.create_index("ix_study_dossiers_org_id", "study_dossiers", ["org_id"], schema="core")
    op.create_index("ix_study_dossiers_owner_user_id", "study_dossiers", ["owner_user_id"], schema="core")


def downgrade() -> None:
    op.drop_table("study_dossiers", schema="core")
    op.drop_column("users", "is_consultant", schema="core")
