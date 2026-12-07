"""Q-CLOCK : paramètres, estimations de migration, évaluations."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin


class QuantumParameters(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Hypothèses du moteur : une version active par organisation, anciennes conservées."""

    __tablename__ = "quantum_parameters"

    version: Mapped[int] = mapped_column(Integer)
    z_cdf: Mapped[dict[str, float]] = mapped_column(JSONB)
    threshold: Mapped[float] = mapped_column(Float, default=0.2, server_default="0.2")
    runs: Mapped[int] = mapped_column(Integer, default=10000, server_default="10000")
    seed: Mapped[int] = mapped_column(Integer, default=2026, server_default="2026")
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    justification: Mapped[str | None] = mapped_column(String(1000))


class MigrationEstimate(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Durée Y de migration d'un actif fixée par un humain (sinon : défaut selon le type)."""

    __tablename__ = "migration_estimates"
    __table_args__ = (UniqueConstraint("asset_id", name="uq_migration_estimate_asset"),)

    asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    years: Mapped[float] = mapped_column(Float)
    blocking_dependencies: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    note: Mapped[str | None] = mapped_column(String(1000))
    # Incertitudes d'expert (lois triangulaires) : {"y": {min,max}, "x": {min,max},
    # "capacity": {min,mode,max}} ; absent = grandeurs déterministes (calcul analytique).
    uncertainty: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    set_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class QuantumAssessment(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Dernière évaluation Mosca d'un actif."""

    __tablename__ = "quantum_assessments"
    __table_args__ = (UniqueConstraint("asset_id", name="uq_quantum_assessment_asset"),)

    asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    vulnerable: Mapped[bool] = mapped_column(Boolean)
    x_years: Mapped[float] = mapped_column(Float)
    y_years: Mapped[float] = mapped_column(Float)
    y_source: Mapped[str] = mapped_column(String(20))  # default | manual
    p_exposure: Mapped[float] = mapped_column(Float)
    d_star_years: Mapped[float | None] = mapped_column(Float)
    deadline_date: Mapped[date | None] = mapped_column(Date)
    late: Mapped[bool] = mapped_column(Boolean)
    state: Mapped[str] = mapped_column(String(20))
    priority_score: Mapped[float] = mapped_column(Float)
    parameters_version: Mapped[int] = mapped_column(Integer)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
