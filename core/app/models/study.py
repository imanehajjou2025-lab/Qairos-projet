"""Dossiers d'étude : une entreprise étudiée = une organisation cloisonnée, ouverte par la
consultante au moyen d'un compte qui lui est réservé dans cette organisation."""

import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin


class StudyDossier(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "study_dossiers"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    member_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    # Nom du dossier quand il diffère de celui de l'organisation (données reprises).
    title: Mapped[str | None] = mapped_column(String(200))
    contact: Mapped[str | None] = mapped_column(String(200))
    objective: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
