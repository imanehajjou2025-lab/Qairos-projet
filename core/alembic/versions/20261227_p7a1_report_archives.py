"""historique des rapports générés

Revision ID: p7a1
Revises: p4e1
Create Date: 2026-12-27 22:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'p7a1'
down_revision: str | None = 'p4e1'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'report_archives',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
        sa.Column('format', sa.String(length=4), nullable=False),
        sa.Column('comparison', sa.String(length=450), nullable=True),
        sa.Column('size', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('content', sa.LargeBinary(), nullable=False),
        sa.Column('generated_by', sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(['org_id'], ['core.organizations.id'], name=op.f('fk_report_archives_org_id_organizations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['generated_by'], ['core.users.id'], name=op.f('fk_report_archives_generated_by_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_report_archives')),
        schema='core',
    )
    op.create_index(op.f('ix_report_archives_org_id'), 'report_archives', ['org_id'], schema='core')


def downgrade() -> None:
    op.drop_table('report_archives', schema='core')
