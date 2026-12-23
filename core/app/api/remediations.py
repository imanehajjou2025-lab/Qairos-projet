"""Q-CONTROL : remédiations (workflow à états, vérification indépendante, séparation des tâches)."""

import uuid
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import CurrentOrg, DbSession, client_ip, get_in_org, require_permission
from app.engines.quantum.temporal_engine import effective_status
from app.models import (
    Remediation,
    RemediationEvent,
    RemediationStatus,
    Risk,
    TechnicalFinding,
    User,
)
from app.services import audit, rbac
from app.services import remediation as svc

router = APIRouter(prefix="/remediations", tags=["remédiation (Q-CONTROL)"])
Creator = Depends(require_permission("risk.write"))
Assigner = Depends(require_permission("remediation.assign"))
Submitter = Depends(require_permission("remediation.submit"))
Verifier = Depends(require_permission("remediation.verify"))
Closer = Depends(require_permission("remediation.close"))
Acceptor = Depends(require_permission("risk.accept"))


class RemediationIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=8000)
    finding_id: uuid.UUID | None = None
    risk_id: uuid.UUID | None = None
    audit_finding_id: uuid.UUID | None = None


class RemediationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    status: RemediationStatus
    effective_status: str = ""
    finding_id: uuid.UUID | None
    risk_id: uuid.UUID | None
    audit_finding_id: uuid.UUID | None
    source: str
    owner_id: uuid.UUID | None
    due_date: date | None
    applied_at: datetime | None
    submitted_at: datetime | None
    verified_by: uuid.UUID | None
    verified_at: datetime | None
    verification_method: str | None
    closed_by: uuid.UUID | None
    closed_at: datetime | None
    reopen_count: int
    accepted_by: uuid.UUID | None
    accepted_until: date | None
    decision_note: str | None


class AssignIn(BaseModel):
    owner_id: uuid.UUID
    due_date: date


class SubmitIn(BaseModel):
    note: str = Field(min_length=5, max_length=4000)
    applied_at: datetime | None = None


class VerifyIn(BaseModel):
    method: str = Field(pattern="^(evidence|rescan)$")
    note: str | None = Field(default=None, max_length=4000)


class NoteIn(BaseModel):
    note: str = Field(min_length=5, max_length=4000)


class AcceptIn(BaseModel):
    justification: str = Field(min_length=5, max_length=4000)
    expires_on: date


def _out(r: Remediation) -> RemediationOut:
    out = RemediationOut.model_validate(r)
    out.effective_status = effective_status(r.due_date, r.status.value)
    return out


def _done(
    db: DbSession, user: User, request: Request, r: Remediation, action: str
) -> RemediationOut:
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action=f"remediation.{action}",
        entity_type="remediation",
        entity_id=r.id,
        ip=client_ip(request),
    )
    db.commit()
    return _out(r)


@router.post("", response_model=RemediationOut, status_code=status.HTTP_201_CREATED)
def create(
    body: RemediationIn, request: Request, db: DbSession, user: User = Creator
) -> RemediationOut:
    for field, model in (("finding_id", TechnicalFinding), ("risk_id", Risk)):
        if getattr(body, field):
            get_in_org(db, model, getattr(body, field), user.org_id)
    r = Remediation(org_id=user.org_id, created_by=user.id, **body.model_dump())
    db.add(r)
    db.flush()
    svc.log(db, r, "create", user)
    return _done(db, user, request, r, "create")


@router.get("", response_model=list[RemediationOut])
def list_remediations(
    db: DbSession,
    org_id: CurrentOrg,
    status_: RemediationStatus | None = None,
    owner_id: uuid.UUID | None = None,
    overdue: bool | None = None,
) -> list[RemediationOut]:
    svc.expire_acceptances(db, org_id)
    db.commit()
    stmt = select(Remediation).where(Remediation.org_id == org_id)
    if status_:
        stmt = stmt.where(Remediation.status == status_)
    if owner_id:
        stmt = stmt.where(Remediation.owner_id == owner_id)
    items = [
        _out(r) for r in db.scalars(stmt.order_by(Remediation.due_date, Remediation.created_at))
    ]
    if overdue is not None:
        items = [i for i in items if (i.effective_status == "overdue") == overdue]
    return items


class AssigneeOut(BaseModel):
    id: uuid.UUID
    full_name: str
    role: str


@router.get("/assignees", response_model=list[AssigneeOut])
def assignees(db: DbSession, user: User = Assigner) -> list[AssigneeOut]:
    """Personnes pouvant porter une action (droit de soumettre), sans e-mail : affecter ne demande
    pas le droit de gestion des utilisateurs."""
    stmt = select(User).where(User.org_id == user.org_id, User.is_active).order_by(User.full_name)
    return [
        AssigneeOut(id=u.id, full_name=u.full_name, role=u.role.value)
        for u in db.scalars(stmt)
        if "remediation.submit" in rbac.effective_permissions(db, u)
    ]


@router.get("/{remediation_id}", response_model=RemediationOut)
def get_one(remediation_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> RemediationOut:
    return _out(get_in_org(db, Remediation, remediation_id, org_id))


@router.get("/{remediation_id}/events")
def history(remediation_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> list[dict[str, Any]]:
    r = get_in_org(db, Remediation, remediation_id, org_id)
    rows = db.scalars(
        select(RemediationEvent)
        .where(RemediationEvent.remediation_id == r.id)
        .order_by(RemediationEvent.at)
    )
    return [
        {"action": e.action, "actor_id": e.actor_id, "at": e.at, "payload": e.payload} for e in rows
    ]


@router.post("/{remediation_id}/assign", response_model=RemediationOut)
def assign(
    remediation_id: uuid.UUID,
    body: AssignIn,
    request: Request,
    db: DbSession,
    user: User = Assigner,
) -> RemediationOut:
    r = get_in_org(db, Remediation, remediation_id, user.org_id)
    svc.assign(db, r, user, body.owner_id, body.due_date)
    return _done(db, user, request, r, "assign")


@router.post("/{remediation_id}/submit", response_model=RemediationOut)
def submit(
    remediation_id: uuid.UUID,
    body: SubmitIn,
    request: Request,
    db: DbSession,
    user: User = Submitter,
) -> RemediationOut:
    """Le responsable déclare la correction appliquée (≠ simple recommandation)."""
    r = get_in_org(db, Remediation, remediation_id, user.org_id)
    svc.submit(db, r, user, body.note, body.applied_at)
    return _done(db, user, request, r, "submit")


@router.post("/{remediation_id}/verify", response_model=RemediationOut)
def verify(
    remediation_id: uuid.UUID,
    body: VerifyIn,
    request: Request,
    db: DbSession,
    user: User = Verifier,
) -> RemediationOut:
    r = get_in_org(db, Remediation, remediation_id, user.org_id)
    svc.verify(db, r, user, body.method, body.note)
    return _done(db, user, request, r, "verify")


@router.post("/{remediation_id}/reject", response_model=RemediationOut)
def reject(
    remediation_id: uuid.UUID, body: NoteIn, request: Request, db: DbSession, user: User = Verifier
) -> RemediationOut:
    r = get_in_org(db, Remediation, remediation_id, user.org_id)
    svc.reject(db, r, user, body.note)
    return _done(db, user, request, r, "reject")


@router.post("/{remediation_id}/close", response_model=RemediationOut)
def close(
    remediation_id: uuid.UUID,
    request: Request,
    db: DbSession,
    user: User = Closer,
    body: NoteIn | None = None,
) -> RemediationOut:
    r = get_in_org(db, Remediation, remediation_id, user.org_id)
    svc.close(db, r, user, body.note if body else None)
    return _done(db, user, request, r, "close")


@router.post("/{remediation_id}/accept-risk", response_model=RemediationOut)
def accept_risk(
    remediation_id: uuid.UUID,
    body: AcceptIn,
    request: Request,
    db: DbSession,
    user: User = Acceptor,
) -> RemediationOut:
    r = get_in_org(db, Remediation, remediation_id, user.org_id)
    svc.accept_risk(db, r, user, body.justification, body.expires_on)
    return _done(db, user, request, r, "accept_risk")


@router.post("/{remediation_id}/not-applicable", response_model=RemediationOut)
def not_applicable(
    remediation_id: uuid.UUID, body: NoteIn, request: Request, db: DbSession, user: User = Assigner
) -> RemediationOut:
    r = get_in_org(db, Remediation, remediation_id, user.org_id)
    svc.mark_not_applicable(db, r, user, body.note)
    return _done(db, user, request, r, "not_applicable")


@router.post("/{remediation_id}/reopen", response_model=RemediationOut)
def reopen(
    remediation_id: uuid.UUID, body: NoteIn, request: Request, db: DbSession, user: User = Verifier
) -> RemediationOut:
    r = get_in_org(db, Remediation, remediation_id, user.org_id)
    svc.reopen(db, r, user, body.note)
    return _done(db, user, request, r, "reopen")
