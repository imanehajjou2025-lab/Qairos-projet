"""p4e conversations de l'assistant

Revision ID: p4e1
Revises: p4b1
Create Date: 2026-12-24 12:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'p4e1'
down_revision: str | None = 'p4b1'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _base() -> list[sa.Column]:
    return [
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        'ai_conversations',
        *_base(),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('summary', sa.Text(), server_default='', nullable=False),
        sa.Column('summarized_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('archived', sa.Boolean(), server_default='false', nullable=False),
        sa.ForeignKeyConstraint(['org_id'], ['core.organizations.id'], name=op.f('fk_ai_conversations_org_id_organizations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['core.users.id'], name=op.f('fk_ai_conversations_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_conversations')),
        schema='core',
    )
    op.create_index(op.f('ix_ai_conversations_org_id'), 'ai_conversations', ['org_id'], schema='core')
    op.create_index(op.f('ix_ai_conversations_user_id'), 'ai_conversations', ['user_id'], schema='core')
    op.create_table(
        'ai_messages',
        *_base(),
        sa.Column('conversation_id', sa.Uuid(), nullable=False),
        sa.Column('role', sa.String(length=10), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('intent', sa.String(length=20), nullable=True),
        sa.Column('entity_refs', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('analysis_id', sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(['org_id'], ['core.organizations.id'], name=op.f('fk_ai_messages_org_id_organizations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['conversation_id'], ['core.ai_conversations.id'], name=op.f('fk_ai_messages_conversation_id_ai_conversations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['analysis_id'], ['core.ai_analyses.id'], name=op.f('fk_ai_messages_analysis_id_ai_analyses'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_messages')),
        schema='core',
    )
    op.create_index(op.f('ix_ai_messages_org_id'), 'ai_messages', ['org_id'], schema='core')
    op.create_index(op.f('ix_ai_messages_conversation_id'), 'ai_messages', ['conversation_id'], schema='core')


def downgrade() -> None:
    op.drop_table('ai_messages', schema='core')
    op.drop_table('ai_conversations', schema='core')
