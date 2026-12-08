"""Q-CONTROL (remédiation), M11 (audit) et M12 (registre de preuves signé)."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditedMixin, Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum


class RemediationStatus(enum.StrEnum):
    APPLICABLE = "applicable"
    NOT_APPLICABLE = "not_applicable"
    IN_TREATMENT = "in_treatment"
    AWAITING_VALIDATION = "awaiting_validation"
    VERIFIED = "verified"
    CLOSED = "closed"
    RISK_ACCEPTED = "risk_accepted"


class Remediation(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    __tablename__ = "remediations"
    __table_args__ = (
        CheckConstraint(
            "verified_by IS NULL OR verified_by <> owner_id", name="verifier_not_owner"
        ),
        CheckConstraint("closed_by IS NULL OR closed_by <> owner_id", name="closer_not_owner"),
    )

    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[RemediationStatus] = mapped_column(
        str_enum(RemediationStatus, "remediation_status"),
        default=RemediationStatus.APPLICABLE,
        server_default=RemediationStatus.APPLICABLE.value,
    )
    finding_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("technical_findings.id", ondelete="SET NULL")
    )
    audit_finding_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("audit_findings.id", ondelete="SET NULL")
    )
    risk_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("risks.id", ondelete="SET NULL"))
    source: Mapped[str] = mapped_column(String(20), default="human", server_default="human")
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    due_date: Mapped[date | None] = mapped_column(Date)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_method: Mapped[str | None] = mapped_column(String(20))  # evidence | rescan
    closed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopen_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    accepted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    accepted_until: Mapped[date | None] = mapped_column(Date)
    decision_note: Mapped[str | None] = mapped_column(Text)


class RemediationEvent(IdMixin, OrgScopedMixin, Base):
    """Journal append-only : qui a fait quoi sur une remédiation (séparation des tâches)."""

    __tablename__ = "remediation_events"

    remediation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("remediations.id", ondelete="CASCADE"), index=True
    )
    action: Mapped[str] = mapped_column(String(30))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


# --- M11 Audit -------------------------------------------------------------------------


class MissionStatus(enum.StrEnum):
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class AuditMission(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    __tablename__ = "audit_missions"

    name: Mapped[str] = mapped_column(String(200))
    template: Mapped[str] = mapped_column(String(30), default="standard", server_default="standard")
    campaign: Mapped[str] = mapped_column(String(20), default="periodic", server_default="periodic")
    status: Mapped[MissionStatus] = mapped_column(
        str_enum(MissionStatus, "mission_status"),
        default=MissionStatus.DRAFT,
        server_default=MissionStatus.DRAFT.value,
    )
    lead_auditor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    scope_note: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TestResult(enum.StrEnum):
    PENDING = "pending"
    PASS = "pass"  # noqa: S105
    FAIL = "fail"
    NOT_APPLICABLE = "na"


class AuditTest(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "audit_tests"
    __test__ = False  # pas une classe de test pytest

    mission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("audit_missions.id", ondelete="CASCADE"), index=True
    )
    control_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("controls.id", ondelete="SET NULL")
    )
    criterion: Mapped[str] = mapped_column(String(500))
    result: Mapped[TestResult] = mapped_column(
        str_enum(TestResult, "test_result"),
        default=TestResult.PENDING,
        server_default=TestResult.PENDING.value,
    )
    notes: Mapped[str | None] = mapped_column(Text)
    tested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class AuditFinding(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    __tablename__ = "audit_findings"

    mission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("audit_missions.id", ondelete="CASCADE"), index=True
    )
    test_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("audit_tests.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(300))
    severity: Mapped[str] = mapped_column(String(20))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")


# --- M12 Registre signé ----------------------------------------------------------------


class LedgerKey(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Clé publique de signature de l'organisation (la clé privée reste dans un fichier local)."""

    __tablename__ = "ledger_keys"
    __table_args__ = (UniqueConstraint("org_id", "key_id", name="uq_ledger_key"),)

    key_id: Mapped[str] = mapped_column(String(64))  # SHA-256 de la clé publique
    algorithm: Mapped[str] = mapped_column(String(20))
    public_key: Mapped[bytes] = mapped_column(LargeBinary)
    backend: Mapped[str] = mapped_column(String(30))
    # active (une seule) | retired (ne signe plus, anciens blocs valides) | revoked (compromise)
    status: Mapped[str] = mapped_column(String(10), default="active", server_default="active")
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    revocation_reason: Mapped[str | None] = mapped_column(String(500))
    compromised_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LedgerBlock(IdMixin, OrgScopedMixin, Base):
    __tablename__ = "ledger_blocks"
    __table_args__ = (UniqueConstraint("org_id", "index", name="uq_ledger_block_index"),)

    index: Mapped[int] = mapped_column(Integer)
    prev_hash: Mapped[str] = mapped_column(String(64))
    merkle_root: Mapped[str] = mapped_column(String(64))
    block_hash: Mapped[str] = mapped_column(String(64))
    signature: Mapped[bytes] = mapped_column(LargeBinary)
    key_id: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(20))
    entries_count: Mapped[int] = mapped_column(Integer)
    sealed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LedgerEntry(IdMixin, OrgScopedMixin, Base):
    __tablename__ = "ledger_entries"

    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="SET NULL")
    )
    evidence_sha256: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(
        String(50), default="evidence", server_default="evidence"
    )
    entity_id: Mapped[uuid.UUID | None]
    block_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ledger_blocks.id", ondelete="RESTRICT"), index=True
    )
    position: Mapped[int | None] = mapped_column(Integer)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LedgerAnchor(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Index de confort des ancrages externes du registre (jamais source de vérité : un attaquant
    maître de la base peut le modifier ; la vérité est lue dans les puits externes)."""

    __tablename__ = "ledger_anchors"

    # block (tête de chaîne à chaque scellement) | key (création/rotation/révocation) | heartbeat
    kind: Mapped[str] = mapped_column(String(12))
    block_index: Mapped[int | None] = mapped_column(Integer)
    head_hash: Mapped[str | None] = mapped_column(String(64))
    merkle_root: Mapped[str | None] = mapped_column(String(64))
    key_id: Mapped[str | None] = mapped_column(String(64))
    event: Mapped[str | None] = mapped_column(String(20))
    record: Mapped[dict[str, Any]] = mapped_column(JSONB)  # enregistrement publié, tel quel
    record_sha256: Mapped[str] = mapped_column(String(64))
    sink: Mapped[str] = mapped_column(String(12))  # git | tsa
    status: Mapped[str] = mapped_column(String(10), default="pending", server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    reference: Mapped[str | None] = mapped_column(String(500))  # commit Git, empreinte du jeton TSA
    token: Mapped[bytes | None] = mapped_column(LargeBinary)  # jeton RFC 3161 (réponse de la TSA)
    error: Mapped[str | None] = mapped_column(String(500))
    anchored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
