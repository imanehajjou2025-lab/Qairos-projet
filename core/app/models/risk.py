"""M9 Risques (méthode ISO 27005 paramétrable) et M10 Conformité."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditedMixin, Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum


class RiskSettings(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Échelles et seuils de la méthode de l'organisation (une ligne par organisation)."""

    __tablename__ = "risk_settings"
    __table_args__ = (UniqueConstraint("org_id", name="uq_risk_settings_org"),)

    likelihood_labels: Mapped[list[str]] = mapped_column(JSONB)
    impact_labels: Mapped[list[str]] = mapped_column(JSONB)
    # Bandes sur le score vraisemblance × impact : [{"max": 6, "label": "faible"}, …]
    bands: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    acceptance_max_level: Mapped[int] = mapped_column(Integer, default=6, server_default="6")
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class RiskScenario(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    __tablename__ = "risk_scenarios"

    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    ebios_ref: Mapped[str | None] = mapped_column(String(100))
    threat: Mapped[str | None] = mapped_column(String(300))


class RiskStatus(enum.StrEnum):
    OPEN = "open"
    TREATED = "treated"
    ACCEPTED = "accepted"
    CLOSED = "closed"


class RiskTreatment(enum.StrEnum):
    MITIGATE = "mitigate"
    ACCEPT = "accept"
    TRANSFER = "transfer"
    AVOID = "avoid"


class Risk(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    __tablename__ = "risks"
    __table_args__ = (
        CheckConstraint("likelihood BETWEEN 1 AND 5 AND impact BETWEEN 1 AND 5", name="scale"),
    )

    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    scenario_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("risk_scenarios.id", ondelete="SET NULL")
    )
    likelihood: Mapped[int] = mapped_column(SmallInteger)
    impact: Mapped[int] = mapped_column(SmallInteger)
    level: Mapped[int] = mapped_column(Integer)
    band: Mapped[str] = mapped_column(String(30))
    residual_likelihood: Mapped[int | None] = mapped_column(SmallInteger)
    residual_impact: Mapped[int | None] = mapped_column(SmallInteger)
    residual_level: Mapped[int | None] = mapped_column(Integer)
    residual_band: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[RiskStatus] = mapped_column(
        str_enum(RiskStatus, "risk_status"),
        default=RiskStatus.OPEN,
        server_default=RiskStatus.OPEN.value,
    )
    treatment: Mapped[RiskTreatment | None] = mapped_column(
        str_enum(RiskTreatment, "risk_treatment")
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    source: Mapped[str] = mapped_column(String(20), default="human", server_default="human")
    review_date: Mapped[date | None] = mapped_column(Date)
    accepted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acceptance_note: Mapped[str | None] = mapped_column(Text)


class RiskLink(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Rattache un risque à un actif, un service, un constat technique ou un contrôle."""

    __tablename__ = "risk_links"
    __table_args__ = (
        CheckConstraint(
            "(asset_id IS NOT NULL)::int + (service_id IS NOT NULL)::int"
            " + (finding_id IS NOT NULL)::int + (control_id IS NOT NULL)::int = 1",
            name="exactly_one_target",
        ),
    )

    risk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("risks.id", ondelete="CASCADE"), index=True
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    service_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business_services.id", ondelete="CASCADE")
    )
    finding_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("technical_findings.id", ondelete="CASCADE")
    )
    control_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("controls.id", ondelete="CASCADE")
    )


# --- M10 Conformité --------------------------------------------------------------------


class Framework(IdMixin, TimestampMixin, Base):
    """Référentiel (commun à toutes les organisations ; sources et versions tracées)."""

    __tablename__ = "frameworks"
    __table_args__ = (UniqueConstraint("code", "version", name="uq_framework_code_version"),)

    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[str] = mapped_column(String(50))
    source: Mapped[str] = mapped_column(String(300))
    source_url: Mapped[str | None] = mapped_column(Text)
    license_note: Mapped[str | None] = mapped_column(Text)
    published_on: Mapped[date | None] = mapped_column(Date)
    reference_import_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reference_imports.id", ondelete="SET NULL")
    )


class RequirementType(enum.StrEnum):
    NORMATIVE = "normative"
    RECOMMENDATION = "recommendation"
    REGULATORY = "regulatory"  # obligation réglementaire


class Requirement(IdMixin, TimestampMixin, Base):
    __tablename__ = "requirements"
    __table_args__ = (UniqueConstraint("framework_id", "ref", name="uq_requirement_ref"),)

    framework_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("frameworks.id", ondelete="CASCADE"), index=True
    )
    ref: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(300))
    short_text: Mapped[str | None] = mapped_column(
        Text
    )  # formulation courte propre, jamais le texte de la norme
    type: Mapped[RequirementType] = mapped_column(
        str_enum(RequirementType, "requirement_type"), default=RequirementType.NORMATIVE
    )
    source_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class Control(IdMixin, TimestampMixin, OrgScopedMixin, AuditedMixin, Base):
    __tablename__ = "controls"
    __table_args__ = (UniqueConstraint("org_id", "code", name="uq_control_code"),)

    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class MappingRelation(enum.StrEnum):
    EQUAL = "equal"
    SUBSET = "subset"
    SUPERSET = "superset"
    INTERSECT = "intersect"


class ControlMapping(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "control_mappings"
    __table_args__ = (UniqueConstraint("control_id", "requirement_id", name="uq_mapping"),)

    control_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("controls.id", ondelete="CASCADE"))
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("requirements.id", ondelete="CASCADE")
    )
    relation: Mapped[MappingRelation] = mapped_column(
        str_enum(MappingRelation, "mapping_relation"), default=MappingRelation.EQUAL
    )


class RequirementApplicability(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Déclaration d'applicabilité : une exigence est-elle dans le périmètre de l'organisation ?"""

    __tablename__ = "requirement_applicability"
    __table_args__ = (UniqueConstraint("org_id", "requirement_id", name="uq_applicability"),)

    requirement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("requirements.id", ondelete="CASCADE")
    )
    applicable: Mapped[bool] = mapped_column(Boolean)
    justification: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class AssessmentStatus(enum.StrEnum):
    COMPLIANT = "compliant"
    PARTIAL = "partial"
    NON_COMPLIANT = "non_compliant"
    NOT_ASSESSED = "not_assessed"


class ControlAssessment(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Dernière évaluation d'un contrôle (l'historique reste dans le journal d'audit)."""

    __tablename__ = "control_assessments"
    __table_args__ = (UniqueConstraint("control_id", name="uq_assessment_control"),)

    control_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("controls.id", ondelete="CASCADE"))
    status: Mapped[AssessmentStatus] = mapped_column(
        str_enum(AssessmentStatus, "assessment_status")
    )
    assessed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="SET NULL")
    )
    notes: Mapped[str | None] = mapped_column(Text)
