"""Schémas M1 : rôles, permissions, sessions, séparation des tâches, accès."""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import (
    AccessFindingKind,
    AccessFindingStatus,
    AccessReviewStatus,
    Confidence,
    ReviewDecision,
    Severity,
    SodScope,
)
from app.schemas.assets import PatchModel


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    issued_at: datetime
    expires_at: datetime
    ip: str | None = None
    user_agent: str | None = None
    current: bool = False

    @field_validator("ip", mode="before")
    @classmethod
    def _ip_to_str(cls, value: object) -> str | None:
        return None if value is None else str(value)


# --- Rôles et permissions ----------------------------------------------------------


class PermissionOut(BaseModel):
    code: str
    label: str
    human_only: bool


class RoleOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: str | None
    is_system: bool
    permissions: list[str]
    users_count: int
    sod_conflicts: list[str] = Field(
        default_factory=list, description="Règles de séparation des tâches cumulées par ce rôle"
    )


class RoleCreate(BaseModel):
    code: str = Field(pattern=r"^[a-z][a-z0-9_]{1,49}$")
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    permissions: list[str] = Field(default_factory=list, max_length=100)


class RoleUpdate(PatchModel):
    non_nullable = frozenset({"name"})

    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)


class RolePermissionsUpdate(BaseModel):
    permissions: list[str] = Field(max_length=100)


class MatrixOut(BaseModel):
    roles: list[str]
    permissions: list[PermissionOut]
    grants: dict[str, list[str]] = Field(description="code de permission → codes de rôles")


class UserRolesUpdate(BaseModel):
    role_ids: list[uuid.UUID] = Field(max_length=20)


class UserPermissionsOut(BaseModel):
    primary_role: str
    additional_roles: list[str]
    permissions: dict[str, list[str]] = Field(description="permission → rôles qui l'accordent")
    sod_conflicts: list[str]


class ServiceTokenRequest(BaseModel):
    days: int = Field(default=30, ge=1, le=90)


class ServiceTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_at: datetime
    session_id: uuid.UUID


# --- Séparation des tâches ---------------------------------------------------------


class SodRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    description: str
    action_a: str
    action_b: str
    scope: SodScope
    severity: Severity
    active: bool


class SodRuleCreate(BaseModel):
    code: str = Field(pattern=r"^[a-z][a-z0-9-]{1,79}$")
    description: str = Field(min_length=5, max_length=1000)
    action_a: str
    action_b: str
    scope: SodScope
    severity: Severity = Severity.MEDIUM

    @field_validator("action_b")
    @classmethod
    def _different(cls, value: str, info: Any) -> str:
        if value == info.data.get("action_a"):
            raise ValueError("Les deux actions doivent être différentes")
        return value


class SodRuleUpdate(PatchModel):
    non_nullable = frozenset({"description", "severity", "active"})

    description: str | None = Field(default=None, min_length=5, max_length=1000)
    severity: Severity | None = None
    active: bool | None = None


# --- Analyse et revues d'accès ------------------------------------------------------


class AccessFindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: AccessFindingKind
    user_id: uuid.UUID | None
    severity: Severity
    confidence: Confidence
    justification: str
    recommended_action: str
    details: dict[str, Any]
    status: AccessFindingStatus
    first_detected_at: datetime
    last_detected_at: datetime
    resolved_at: datetime | None
    decision_note: str | None


class AccessFindingDecision(BaseModel):
    status: AccessFindingStatus
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("status")
    @classmethod
    def _human_statuses(cls, value: AccessFindingStatus) -> AccessFindingStatus:
        if value not in (
            AccessFindingStatus.ACKNOWLEDGED,
            AccessFindingStatus.DISMISSED,
            AccessFindingStatus.OPEN,
        ):
            raise ValueError("Statut non modifiable manuellement (« resolved » est automatique)")
        return value


class AnalysisRunOut(BaseModel):
    detected: int
    created: int
    updated: int
    reopened: int
    resolved: int


class AccessReviewCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    due_date: date | None = None
    roles: list[str] | None = Field(
        default=None, description="Limiter la revue aux utilisateurs de ces rôles principaux"
    )


class AccessReviewItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    snapshot: dict[str, Any]
    decision: ReviewDecision
    reviewer_id: uuid.UUID | None
    decided_at: datetime | None
    comment: str | None
    applied_at: datetime | None


class AccessReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    status: AccessReviewStatus
    due_date: date | None
    created_by: uuid.UUID | None
    completed_at: datetime | None
    created_at: datetime
    items_total: int = 0
    items_pending: int = 0
    items_to_apply: int = 0
    effective_status: str = ""


class AccessReviewDetailOut(AccessReviewOut):
    items: list[AccessReviewItemOut]


class ReviewItemDecision(BaseModel):
    decision: ReviewDecision
    comment: str | None = Field(default=None, max_length=2000)

    @field_validator("decision")
    @classmethod
    def _not_pending(cls, value: ReviewDecision) -> ReviewDecision:
        if value == ReviewDecision.PENDING:
            raise ValueError("Une décision doit être « keep », « revoke » ou « modify »")
        return value


class DomainEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    kind: str
    entity_type: str | None
    entity_id: uuid.UUID | None
    payload: dict[str, Any]
    processed_at: datetime | None
    attempts: int
    error: str | None


class EventStatsOut(BaseModel):
    pending: int
    failed: int
    processed: int


class ProcessResultOut(BaseModel):
    processed: int
    failed: int
