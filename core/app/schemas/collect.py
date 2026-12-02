"""Schémas de la collecte : périmètres et observations.

Le lot d'ingestion suit le contrat partagé `contracts/observation.schema.json`.
"""

import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import (
    Confidence,
    MatchType,
    ObservationStatus,
    ObservationType,
    Severity,
    Verification,
)
from app.schemas.assets import Name, OptStr, PatchModel
from app.services.scope import normalize_entry, normalize_host

MAX_NORMALIZED_BYTES = 64 * 1024


def _entries(values: list[str]) -> list[str]:
    out: list[str] = []
    for value in values:
        entry = normalize_entry(value)
        if entry not in out:
            out.append(entry)
    return out


# --- Périmètres ------------------------------------------------------------------


class ScopeCreate(BaseModel):
    name: Name = Field(min_length=1, max_length=200)
    targets: list[str] = Field(min_length=1, max_length=500)
    exclusions: list[str] = Field(default_factory=list, max_length=500)
    rate_limit: int = Field(default=10, ge=1, le=1000, description="Requêtes par seconde")
    active: bool = True

    _targets = field_validator("targets", "exclusions")(_entries)


class ScopeUpdate(PatchModel):
    non_nullable = frozenset({"name", "targets", "exclusions", "rate_limit", "active"})

    name: Name | None = Field(default=None, min_length=1, max_length=200)
    targets: list[str] | None = Field(default=None, min_length=1, max_length=500)
    exclusions: list[str] | None = Field(default=None, max_length=500)
    rate_limit: int | None = Field(default=None, ge=1, le=1000)
    active: bool | None = None

    @field_validator("targets", "exclusions")
    @classmethod
    def _norm(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _entries(values)


class ScopeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    targets: list[str]
    exclusions: list[str]
    rate_limit: int
    active: bool
    created_at: datetime
    updated_at: datetime


class ScopeCheck(BaseModel):
    target: str


class ScopeCheckOut(BaseModel):
    target: str
    allowed: bool
    reason: str


# --- Ingestion (contrat partagé) -------------------------------------------------


class ObservationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_tool: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,49}$")
    connector_version: str = Field(min_length=1, max_length=50)
    type: ObservationType
    target: str = Field(min_length=1, max_length=253)
    port: int | None = Field(default=None, ge=1, le=65535)
    identifier: str = Field(min_length=1, max_length=200)
    title: OptStr = Field(default=None, max_length=300)
    severity: Severity
    confidence: Confidence = Confidence.MEDIUM
    observed_at: datetime | None = None
    normalized: dict[str, Any] = Field(default_factory=dict)
    raw_ref: OptStr = Field(default=None, max_length=500)
    sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    @field_validator("target")
    @classmethod
    def _target(cls, value: str) -> str:
        return normalize_host(value)

    @field_validator("identifier")
    @classmethod
    def _identifier(cls, value: str) -> str:
        return value.strip()

    @field_validator("observed_at")
    @classmethod
    def _aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)  # sans fuseau : UTC
        return value

    @field_validator("normalized")
    @classmethod
    def _size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value, default=str)) > MAX_NORMALIZED_BYTES:
            raise ValueError("données normalisées trop volumineuses (64 Ko maximum)")
        return value


class ObservationBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_id: uuid.UUID
    observations: list[ObservationIn] = Field(min_length=1, max_length=1000)


# --- Lecture ---------------------------------------------------------------------


class MatchOut(BaseModel):
    asset_id: uuid.UUID
    asset_name: str
    match_type: MatchType
    reason: str
    decided_by: uuid.UUID | None
    decided_at: datetime | None


class SightingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_tool: str
    connector_version: str
    observed_at: datetime
    raw_ref: str | None
    sha256: str | None
    scope_id: uuid.UUID | None
    ingested_by: uuid.UUID | None
    created_at: datetime


class ObservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_tool: str
    connector_version: str
    type: ObservationType
    dedup_key: str
    target: str
    port: int | None
    identifier: str
    title: str | None
    severity: Severity
    status: ObservationStatus
    normalized: dict[str, Any]
    raw_ref: str | None
    sha256: str | None
    confidence: Confidence
    verification: Verification
    first_seen: datetime
    last_seen: datetime
    ingested_at: datetime
    scope_id: uuid.UUID | None
    matches: list[MatchOut] = []


class ObservationDetail(ObservationOut):
    sightings: list[SightingOut] = []


class IngestItem(BaseModel):
    index: int
    id: uuid.UUID
    outcome: Literal["created", "updated"]
    dedup_key: str
    matches: list[MatchOut]


class IngestResult(BaseModel):
    created: int
    updated: int
    items: list[IngestItem]


class ObservationUpdate(PatchModel):
    non_nullable = frozenset({"status", "verification"})

    status: ObservationStatus | None = None
    verification: Verification | None = None


class MatchDecision(BaseModel):
    asset_id: uuid.UUID
    decision: Literal["confirm", "reject"]
    reason: OptStr = Field(default=None, max_length=500)
