# ruff: noqa: E501
"""Agents scanners (Kali) et leurs tâches de scan : file de jobs approuvés par un humain."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin


class JobStatus(enum.StrEnum):
    PENDING_APPROVAL = "pending_approval"  # demandé, en attente d'un humain différent du demandeur
    APPROVED = "approved"  # disponible pour un agent
    CLAIMED = "claimed"  # pris par un agent (bail en cours)
    RUNNING = "running"  # l'agent a signalé le démarrage
    UPLOADED = "uploaded"  # rapport reçu, import en cours
    DONE = "done"  # import terminé
    FAILED = "failed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


ACTIVE_STATUSES = (JobStatus.CLAIMED, JobStatus.RUNNING)


class ScannerAgent(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Agent enregistré. Seule l'empreinte SHA-256 du secret est conservée (jamais le secret)."""

    __tablename__ = "scanner_agents"

    name: Mapped[str] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    token_hint: Mapped[str] = mapped_column(String(12))  # début du jeton, pour l'identifier
    allowed_tools: Mapped[list[str]] = mapped_column(JSONB)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ip: Mapped[str | None] = mapped_column(String(64))
    version: Mapped[str | None] = mapped_column(String(50))
    hostname: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class AgentNonce(OrgScopedMixin, Base):
    """Nonces déjà vus : un message rejoué (même nonce) est refusé. Purge périodique."""

    __tablename__ = "agent_nonces"

    agent_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scanner_agents.id", ondelete="CASCADE"), primary_key=True
    )
    nonce: Mapped[str] = mapped_column(String(64), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ScanJob(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "scan_jobs"

    scope_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scopes.id", ondelete="CASCADE"))
    tool: Mapped[str] = mapped_column(String(30))
    target: Mapped[str] = mapped_column(String(253))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    status: Mapped[str] = mapped_column(String(20), default=JobStatus.PENDING_APPROVAL.value, index=True)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("scanner_agents.id", ondelete="SET NULL"))
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    import_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))
    tool_version: Mapped[str | None] = mapped_column(String(100))
    report_sha256: Mapped[str | None] = mapped_column(String(64))
    report_bytes: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
