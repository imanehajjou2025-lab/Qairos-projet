"""Instantanés d'indicateurs (comparaison avant / après) et rapports."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, Integer, LargeBinary, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin


class Snapshot(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Photographie datée des indicateurs de l'organisation (aucune donnée inventée : copie du
    rapport de synthèse au moment de la prise). Immuable : jamais modifiée après création."""

    __tablename__ = "snapshots"

    label: Mapped[str] = mapped_column(String(200))
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB)
    ledger_head: Mapped[str | None] = mapped_column(String(64))  # tête du registre à cet instant
    taken_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ReportArchive(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Rapport généré, conservé tel quel avec sa date et son empreinte. Jamais modifié."""

    __tablename__ = "report_archives"

    format: Mapped[str] = mapped_column(String(4))  # pdf | html
    comparison: Mapped[str | None] = mapped_column(String(450))  # « avant → après »
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    generated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
