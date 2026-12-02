"""M2–M4 — actifs, historique, services métier, zones, dépendances, flux."""

import enum
import uuid
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, OrgScopedMixin, TimestampMixin, str_enum


class AssetType(enum.StrEnum):
    IT = "it"
    CLOUD = "cloud"
    OT = "ot"
    IOT = "iot"
    APP = "app"
    NETWORK = "network"


class Zone(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "zones"
    __table_args__ = (
        UniqueConstraint("org_id", "name"),
        CheckConstraint("trust_level BETWEEN 1 AND 4", name="trust_level_range"),
    )

    name: Mapped[str] = mapped_column(String(200))
    # 1 = non fiable (Internet, DMZ) … 4 = très fiable (cœur de réseau).
    trust_level: Mapped[int] = mapped_column(SmallInteger)
    description: Mapped[str | None] = mapped_column(Text)


class Asset(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("org_id", "name"),
        CheckConstraint("criticality BETWEEN 1 AND 4", name="criticality_range"),
        CheckConstraint("dgssi_level BETWEEN 1 AND 4", name="dgssi_level_range"),
    )

    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[AssetType] = mapped_column(str_enum(AssetType, "asset_type"))
    hostname: Mapped[str | None] = mapped_column(String(253), index=True)
    ip: Mapped[str | None] = mapped_column(INET, index=True)
    fqdn: Mapped[str | None] = mapped_column(String(253), index=True)
    owner: Mapped[str | None] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(200))
    criticality: Mapped[int] = mapped_column(SmallInteger, default=2, server_default="2")
    dgssi_level: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    internet_exposed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("zones.id", ondelete="SET NULL"), index=True
    )


class AssetHistory(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "asset_history"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    diff: Mapped[dict[str, Any]] = mapped_column(JSONB)


class BusinessService(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "business_services"
    __table_args__ = (
        UniqueConstraint("org_id", "name"),
        CheckConstraint("dgssi_level BETWEEN 1 AND 4", name="dgssi_level_range"),
        CheckConstraint(
            "confidentiality_years BETWEEN 0 AND 100", name="confidentiality_years_range"
        ),
    )

    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    dgssi_level: Mapped[int] = mapped_column(SmallInteger)
    # Durée X pendant laquelle les données doivent rester confidentielles (années).
    confidentiality_years: Mapped[int] = mapped_column(Integer)
    justification: Mapped[str | None] = mapped_column(Text)


class ServiceAsset(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    __tablename__ = "service_assets"
    __table_args__ = (UniqueConstraint("service_id", "asset_id"),)

    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("business_services.id", ondelete="CASCADE"), index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )


class Dependency(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """« source dépend de target » (ex. application → serveur qui l'héberge)."""

    __tablename__ = "dependencies"
    __table_args__ = (
        UniqueConstraint("source_asset_id", "target_asset_id", "kind"),
        CheckConstraint("source_asset_id <> target_asset_id", name="no_self_dependency"),
    )

    source_asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    target_asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(50), default="depends_on")


class Flow(IdMixin, TimestampMixin, OrgScopedMixin, Base):
    """Flux réseau entre deux actifs, avec la cryptographie qui le protège (P5)."""

    __tablename__ = "flows"
    __table_args__ = (
        CheckConstraint("port IS NULL OR port BETWEEN 1 AND 65535", name="port_range"),
    )

    source_asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    target_asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    protocol: Mapped[str] = mapped_column(String(30))
    port: Mapped[int | None] = mapped_column(Integer)
    service_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("business_services.id", ondelete="SET NULL"), index=True
    )
    description: Mapped[str | None] = mapped_column(Text)
    crypto_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("crypto_assets.id", ondelete="SET NULL"), index=True
    )
