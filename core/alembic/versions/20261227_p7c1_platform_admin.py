"""administrateur principal de la plateforme

Revision ID: p7c1
Revises: p7b1
Create Date: 2026-12-27 23:55:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "p7c1"
down_revision: str | None = "p7b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "is_platform_admin", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        schema="core",
    )


def downgrade() -> None:
    op.drop_column("users", "is_platform_admin", schema="core")
