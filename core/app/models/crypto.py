"""M7 — inventaire cryptographique (Q-CLOCK) et suivi des tâches longues."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum
from app.services.crypto.classify import CryptoUsage, PqcStatus


class CryptoAsset(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Un algorithme, protocole ou certificat observé sur une cible (inventaire courant + passé)."""

    __tablename__ = "crypto_assets"

    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )  # null tant que l'observation n'est rattachée à aucun actif confirmé
    observation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("observations.id", ondelete="SET NULL"), index=True
    )
    target: Mapped[str] = mapped_column(String(253), index=True)
    port: Mapped[int | None] = mapped_column(Integer)
    protocol: Mapped[str] = mapped_column(String(20))  # tls | ssh | code
    algorithm: Mapped[str] = mapped_column(String(100))
    key_size: Mapped[int | None] = mapped_column(Integer)
    curve: Mapped[str | None] = mapped_column(String(50))
    usage: Mapped[CryptoUsage] = mapped_column(str_enum(CryptoUsage, "crypto_usage"))
    certificate: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    quantum_vulnerable: Mapped[bool] = mapped_column(Boolean, index=True)
    pqc_status: Mapped[PqcStatus] = mapped_column(str_enum(PqcStatus, "pqc_status"), index=True)
    classical_weakness: Mapped[str | None] = mapped_column(Text)
    nist_quantum_level: Mapped[int | None] = mapped_column(SmallInteger)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Rempli quand un nouveau scan réussi ne voit plus cet élément (migration effectuée).
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TaskStatus(enum.StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILURE = "failure"


class Task(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Tâche longue (scan, évaluation, import) : `GET /tasks/{id}` lit cette table (cloisonnée)."""

    __tablename__ = "tasks"

    kind: Mapped[str] = mapped_column(String(50))
    status: Mapped[TaskStatus] = mapped_column(
        str_enum(TaskStatus, "task_status"),
        default=TaskStatus.PENDING,
        server_default=TaskStatus.PENDING.value,
    )
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
