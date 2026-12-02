"""Modèles SQLAlchemy. Importer ici chaque module de modèles pour Alembic."""

from app.models.assets import (
    Asset,
    AssetHistory,
    AssetType,
    BusinessService,
    Dependency,
    Flow,
    ServiceAsset,
    Zone,
)
from app.models.base import Base
from app.models.collect import (
    Confidence,
    MatchType,
    Observation,
    ObservationMatch,
    ObservationSighting,
    ObservationStatus,
    ObservationType,
    Scope,
    Severity,
    Verification,
)
from app.models.crypto import CryptoAsset, Task, TaskStatus
from app.models.org import AuditLog, Organization, Role, User

__all__ = [
    "Asset",
    "AssetHistory",
    "AssetType",
    "AuditLog",
    "Base",
    "BusinessService",
    "Confidence",
    "CryptoAsset",
    "MatchType",
    "Observation",
    "ObservationMatch",
    "ObservationSighting",
    "ObservationStatus",
    "ObservationType",
    "Scope",
    "Severity",
    "Task",
    "TaskStatus",
    "Verification",
    "Dependency",
    "Flow",
    "Organization",
    "Role",
    "ServiceAsset",
    "User",
    "Zone",
]
