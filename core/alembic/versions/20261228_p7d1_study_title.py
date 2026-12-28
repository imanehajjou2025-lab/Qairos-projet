"""titre propre au dossier d'étude

Revision ID: p7d1
Revises: p7c1
Create Date: 2026-12-28 00:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "p7d1"
down_revision: str | None = "p7c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("study_dossiers", sa.Column("title", sa.String(length=200)), schema="core")


def downgrade() -> None:
    op.drop_column("study_dossiers", "title", schema="core")
