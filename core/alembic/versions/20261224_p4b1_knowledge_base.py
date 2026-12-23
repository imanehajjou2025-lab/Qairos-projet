"""p4b knowledge base (pgvector)

Revision ID: p4b1
Revises: p6a1
Create Date: 2026-12-24 09:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.types import UserDefinedType

revision: str = 'p4b1'
down_revision: str | None = 'p6a1'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


class Vector(UserDefinedType):
    cache_ok = True

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def get_col_spec(self, **_) -> str:  # type: ignore[no-untyped-def]
        return f"vector({self.dim})"


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


_GRANTS = {
    "knowledge.read": ("admin", "rssi", "analyst", "auditor", "executive"),
    "knowledge.read.confidential": ("admin", "rssi", "auditor"),
    "knowledge.write": ("admin", "rssi", "analyst"),
    "knowledge.manage": ("admin", "rssi"),
}


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        'kb_documents',
        sa.Column('org_id', sa.Uuid(), nullable=True),
        sa.Column('kind', _enum('kb_document_kind', 'framework', 'upload'), nullable=False),
        sa.Column('framework_id', sa.Uuid(), nullable=True),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('filename', sa.String(length=300), nullable=True),
        sa.Column('mime', sa.String(length=100), nullable=True),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('classification', _enum('kb_classification', 'public', 'internal', 'confidential'),
                  server_default='internal', nullable=False),
        sa.Column('status', _enum('kb_document_status', 'active', 'archived'),
                  server_default='active', nullable=False),
        sa.Column('language', sa.String(length=8), server_default='fr', nullable=False),
        sa.Column('chunk_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('embedded_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('rights_confirmed', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('signals', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('version', sa.String(length=50), nullable=True),
        sa.Column('uploaded_by', sa.Uuid(), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['org_id'], ['core.organizations.id'], name=op.f('fk_kb_documents_org_id_organizations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['framework_id'], ['core.frameworks.id'], name=op.f('fk_kb_documents_framework_id_frameworks'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['core.users.id'], name=op.f('fk_kb_documents_uploaded_by_users'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_kb_documents')),
        sa.UniqueConstraint('org_id', 'sha256', name='uq_kb_documents_org_sha256'),
        schema='core',
    )
    op.create_index(op.f('ix_kb_documents_org_id'), 'kb_documents', ['org_id'], schema='core')
    op.create_index(op.f('ix_kb_documents_framework_id'), 'kb_documents', ['framework_id'], schema='core')
    op.create_table(
        'kb_chunks',
        sa.Column('document_id', sa.Uuid(), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=True),
        sa.Column('classification', _enum('kb_classification', 'public', 'internal', 'confidential'), nullable=False),
        sa.Column('ordinal', sa.Integer(), nullable=False),
        sa.Column('section', sa.String(length=200), nullable=True),
        sa.Column('page', sa.Integer(), nullable=True),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('embedding', Vector(1024), nullable=True),
        sa.Column('embed_model', sa.String(length=100), nullable=True),
        sa.Column('tsv', postgresql.TSVECTOR(), sa.Computed("to_tsvector('french', text)", persisted=True), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['document_id'], ['core.kb_documents.id'], name=op.f('fk_kb_chunks_document_id_kb_documents'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['org_id'], ['core.organizations.id'], name=op.f('fk_kb_chunks_org_id_organizations'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_kb_chunks')),
        schema='core',
    )
    op.create_index(op.f('ix_kb_chunks_document_id'), 'kb_chunks', ['document_id'], schema='core')
    op.create_index(op.f('ix_kb_chunks_org_id'), 'kb_chunks', ['org_id'], schema='core')
    op.create_index('ix_kb_chunks_tsv', 'kb_chunks', ['tsv'], schema='core', postgresql_using='gin')
    op.create_index('ix_kb_chunks_document_id_ordinal', 'kb_chunks', ['document_id', 'ordinal'], schema='core')
    # Permissions par défaut des rôles système, pour les organisations déjà créées.
    for code, roles in _GRANTS.items():
        op.execute(
            "INSERT INTO core.role_permissions (role_id, org_id, permission_code) "
            f"SELECT r.id, r.org_id, '{code}' FROM core.roles r "
            f"WHERE r.is_system AND r.code IN ({', '.join(repr(x) for x in roles)}) "
            "ON CONFLICT DO NOTHING"
        )
    # Pas d'index ANN (HNSW) : le filtre (organisation, classification) est appliqué avant le classement
    # et un index approché perdrait des résultats filtrés ; la recherche exacte suffit sous ~50 000 passages.


def downgrade() -> None:
    op.execute("DELETE FROM core.role_permissions WHERE permission_code LIKE 'knowledge.%'")
    op.drop_table('kb_chunks', schema='core')
    op.drop_table('kb_documents', schema='core')
