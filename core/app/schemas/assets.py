"""Schémas M2–M4 : actifs, zones, services métier, dépendances, flux, graphe."""

import ipaddress
import re
import uuid
from datetime import datetime
from typing import Annotated, Any, ClassVar, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models import AssetType

HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))*\.?$"
)


def _blank_to_none(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _hostname(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.lower().rstrip(".")
    if not HOSTNAME_RE.match(value):
        raise ValueError("nom d'hôte invalide")
    return value


def _ip(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        raise ValueError("adresse IP invalide") from None


OptStr = Annotated[str | None, BeforeValidator(_blank_to_none)]
Hostname = Annotated[str | None, BeforeValidator(_blank_to_none), AfterValidator(_hostname)]
IpAddress = Annotated[str | None, BeforeValidator(_blank_to_none), AfterValidator(_ip)]
Name = Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v)]
Level = Annotated[int, Field(ge=1, le=4)]


def _ip_out(value: object) -> str | None:
    return None if value is None else str(value)


class PatchModel(BaseModel):
    """Base des mises à jour partielles : refuse null pour les champs obligatoires."""

    non_nullable: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def _no_null_on_required(self) -> "PatchModel":
        for field in self.model_fields_set & self.non_nullable:
            if getattr(self, field) is None:
                raise ValueError(f"le champ « {field} » ne peut pas être vide")
        return self


# --- Zones -----------------------------------------------------------------------


class ZoneBase(BaseModel):
    name: Name = Field(min_length=1, max_length=200)
    trust_level: Level = Field(description="1 = non fiable (Internet, DMZ) … 4 = très fiable")
    description: OptStr = None


class ZoneCreate(ZoneBase):
    pass


class ZoneUpdate(PatchModel):
    non_nullable = frozenset({"name", "trust_level"})

    name: Name | None = Field(default=None, min_length=1, max_length=200)
    trust_level: Level | None = None
    description: OptStr = None


class ZoneOut(ZoneBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


# --- Actifs ----------------------------------------------------------------------


class AssetFields(BaseModel):
    name: Name = Field(min_length=1, max_length=200)
    type: AssetType
    hostname: Hostname = None
    ip: IpAddress = None
    fqdn: Hostname = None
    owner: OptStr = Field(default=None, max_length=200)
    location: OptStr = Field(default=None, max_length=200)
    criticality: Level = 2
    dgssi_level: Level = 1
    internet_exposed: bool = False
    zone_id: uuid.UUID | None = None


class AssetCreate(AssetFields):
    pass


class AssetUpdate(PatchModel):
    """Mise à jour partielle : seuls les champs envoyés sont modifiés."""

    non_nullable = frozenset(
        {"name", "type", "criticality", "dgssi_level", "internet_exposed", "archived"}
    )

    name: Name | None = Field(default=None, min_length=1, max_length=200)
    type: AssetType | None = None
    hostname: Hostname = None
    ip: IpAddress = None
    fqdn: Hostname = None
    owner: OptStr = Field(default=None, max_length=200)
    location: OptStr = Field(default=None, max_length=200)
    criticality: Level | None = None
    dgssi_level: Level | None = None
    internet_exposed: bool | None = None
    zone_id: uuid.UUID | None = None
    archived: bool | None = None


class AssetOut(AssetFields):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    archived: bool
    created_at: datetime
    updated_at: datetime
    x_years: int | None = Field(
        default=None,
        description="Durée de confidentialité propagée (années) ; null si aucun service",
    )

    _ip_out = field_validator("ip", mode="before")(_ip_out)


class AssetHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    asset_id: uuid.UUID
    changed_by: uuid.UUID | None
    diff: dict[str, Any]
    created_at: datetime


class ImportRowError(BaseModel):
    line: int
    errors: list[str]


class ImportReport(BaseModel):
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    errors: list[ImportRowError] = []
    dry_run: bool = False


# --- Services métier -------------------------------------------------------------


class ServiceBase(BaseModel):
    name: Name = Field(min_length=1, max_length=200)
    description: OptStr = None
    dgssi_level: Level
    confidentiality_years: int = Field(
        ge=0, le=100, description="Durée X pendant laquelle les données restent secrètes (années)"
    )
    justification: OptStr = None


class ServiceCreate(ServiceBase):
    pass


class ServiceUpdate(PatchModel):
    non_nullable = frozenset({"name", "dgssi_level", "confidentiality_years"})

    name: Name | None = Field(default=None, min_length=1, max_length=200)
    description: OptStr = None
    dgssi_level: Level | None = None
    confidentiality_years: int | None = Field(default=None, ge=0, le=100)
    justification: OptStr = None


class ServiceOut(ServiceBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ServiceAssetLink(BaseModel):
    asset_id: uuid.UUID


# --- Dépendances et flux ---------------------------------------------------------


class DependencyCreate(BaseModel):
    source_asset_id: uuid.UUID = Field(description="L'actif qui dépend…")
    target_asset_id: uuid.UUID = Field(description="…de cet actif")
    kind: Annotated[
        str, BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v)
    ] = Field(default="depends_on", min_length=1, max_length=50, pattern=r"^[a-z0-9_]+$")


class DependencyOut(DependencyCreate):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime


Protocol = Annotated[
    str,
    BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
    Field(min_length=1, max_length=30, pattern=r"^[a-z0-9._/-]+$"),
]


class FlowCreate(BaseModel):
    source_asset_id: uuid.UUID
    target_asset_id: uuid.UUID
    protocol: Protocol
    port: int | None = Field(default=None, ge=1, le=65535)
    service_id: uuid.UUID | None = None
    description: OptStr = None
    crypto_asset_id: uuid.UUID | None = Field(
        default=None, description="Élément cryptographique qui protège le flux (P5)"
    )


class FlowUpdate(PatchModel):
    non_nullable = frozenset({"protocol"})

    protocol: Protocol | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    service_id: uuid.UUID | None = None
    description: OptStr = None
    crypto_asset_id: uuid.UUID | None = None


class FlowOut(FlowCreate):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    x_years: int | None = Field(
        default=None, description="max(X source, X cible, X du service du flux)"
    )


# --- Propagation de X (P3) -------------------------------------------------------


class PathStepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    asset_id: uuid.UUID
    name: str


class ContributionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    service_id: uuid.UUID
    service_name: str
    confidentiality_years: int
    direct: bool
    path: list[PathStepOut]


class ConfidentialityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    asset_id: uuid.UUID
    x_years: int | None
    contributions: list[ContributionOut]


# --- Graphe ----------------------------------------------------------------------

NodeKind = Literal["asset", "service", "zone"]
EdgeKind = Literal["dependency", "flow", "supports"]


class GraphNode(BaseModel):
    id: uuid.UUID
    kind: NodeKind
    label: str
    data: dict[str, Any]


class GraphEdge(BaseModel):
    id: str
    kind: EdgeKind
    source: uuid.UUID
    target: uuid.UUID
    data: dict[str, Any] = {}


class Graph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
