"""Schémas du module cryptographique (P5) et des tâches longues."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import TaskStatus
from app.services.crypto.classify import CryptoUsage, PqcStatus
from app.services.scope import normalize_host

DEFAULT_PORTS = {"tls": 443, "ssh": 22}


class ScanTarget(BaseModel):
    host: str = Field(min_length=1, max_length=253)
    protocol: Literal["tls", "ssh"]
    port: int | None = Field(default=None, ge=1, le=65535)

    @field_validator("host")
    @classmethod
    def _host(cls, value: str) -> str:
        return normalize_host(value)

    @model_validator(mode="after")
    def _default_port(self) -> "ScanTarget":
        if self.port is None:
            self.port = DEFAULT_PORTS[self.protocol]
        return self


class CryptoScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_id: uuid.UUID
    targets: list[ScanTarget] | None = Field(
        default=None,
        max_length=100,
        description="Cibles explicites ; par défaut : actifs du périmètre, TLS 443 et SSH 22",
    )


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    status: TaskStatus
    params: dict[str, Any]
    result: dict[str, Any] | None
    error: str | None
    created_by: uuid.UUID | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class TaskAccepted(BaseModel):
    task_id: uuid.UUID
    status: TaskStatus
    targets: int


class CryptoAssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    asset_id: uuid.UUID | None
    observation_id: uuid.UUID | None
    target: str
    port: int | None
    protocol: str
    algorithm: str
    key_size: int | None
    curve: str | None
    usage: CryptoUsage
    certificate: dict[str, Any] | None
    quantum_vulnerable: bool
    pqc_status: PqcStatus
    classical_weakness: str | None
    nist_quantum_level: int | None
    details: dict[str, Any]
    first_seen: datetime
    last_seen: datetime
    retired_at: datetime | None


class CodeScanResult(BaseModel):
    findings: int
    quantum_vulnerable: int
    observations_created: int
    observations_updated: int
    inventory: dict[str, int]
