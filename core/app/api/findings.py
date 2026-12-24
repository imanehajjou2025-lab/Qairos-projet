"""Constats techniques (Q-THREAT) : évaluation, consultation, décision humaine."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.deps import Collector, CurrentOrg, DbSession, ObservationReviewer, client_ip, get_in_org
from app.errors import bad_request
from app.models import (
    Applicability,
    FindingStatus,
    FindingVerification,
    TechnicalFinding,
)
from app.services import audit, events, threat

router = APIRouter(prefix="/findings", tags=["vulnérabilités (Q-THREAT)"])


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    asset_id: uuid.UUID | None
    target: str | None
    cve_id: str
    product: str
    version: str | None
    applicability: Applicability
    verification: FindingVerification
    status: FindingStatus
    reason: str | None
    sources: list[str]
    evidence_level: str | None
    cvss_score: float | None
    in_kev: bool
    epss: float | None
    priority_score: float
    priority_band: int
    priority_explanation: dict
    decision_note: str | None
    first_seen: datetime
    last_seen: datetime


class FindingDecision(BaseModel):
    verification: FindingVerification | None = None
    status: FindingStatus | None = None
    note: str | None = Field(default=None, max_length=2000)


@router.post("/evaluate")
def evaluate(request: Request, db: DbSession, user: Collector) -> dict[str, int]:
    """Recalcule applicabilité et priorités à partir des logiciels et vulnérabilités observés."""
    result = threat.evaluate_org(db, user.org_id)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="findings.evaluate", payload=result,
        ip=client_ip(request),
    )  # fmt: skip
    events.emit(db, user.org_id, "findings.evaluated", payload=result)
    db.commit()
    return result


@router.get("", response_model=list[FindingOut])
def list_findings(
    db: DbSession,
    org_id: CurrentOrg,
    applicability: Applicability | None = None,
    status: FindingStatus | None = None,
    asset_id: uuid.UUID | None = None,
    min_band: int | None = Query(default=None, ge=1, le=4),
    in_kev: bool | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> list[TechnicalFinding]:
    stmt = select(TechnicalFinding).where(
        TechnicalFinding.org_id == org_id, threat.on_active_asset()
    )
    if applicability:
        stmt = stmt.where(TechnicalFinding.applicability == applicability)
    if status:
        stmt = stmt.where(TechnicalFinding.status == status)
    if asset_id:
        stmt = stmt.where(TechnicalFinding.asset_id == asset_id)
    if min_band:
        stmt = stmt.where(TechnicalFinding.priority_band >= min_band)
    if in_kev is not None:
        stmt = stmt.where(TechnicalFinding.in_kev.is_(in_kev))
    stmt = stmt.order_by(TechnicalFinding.priority_score.desc(), TechnicalFinding.cve_id)
    return list(db.scalars(stmt.limit(limit).offset(offset)))


@router.get("/summary")
def summary(db: DbSession, org_id: CurrentOrg) -> dict[str, dict[str, int]]:
    def count(col):  # type: ignore[no-untyped-def]
        rows = db.execute(
            select(col, func.count())
            .where(TechnicalFinding.org_id == org_id, threat.on_active_asset())
            .group_by(col)
        )
        return {str(getattr(k, "value", k)): n for k, n in rows}

    return {
        "by_applicability": count(TechnicalFinding.applicability),
        "by_band": count(TechnicalFinding.priority_band),
        "by_status": count(TechnicalFinding.status),
        "by_verification": count(TechnicalFinding.verification),
    }


@router.get("/{finding_id}", response_model=FindingOut)
def get_finding(finding_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> TechnicalFinding:
    return get_in_org(db, TechnicalFinding, finding_id, org_id)


@router.patch("/{finding_id}", response_model=FindingOut)
def decide(
    finding_id: uuid.UUID,
    body: FindingDecision,
    request: Request,
    db: DbSession,
    user: ObservationReviewer,
) -> TechnicalFinding:
    """Décision humaine. « Corrigé » n'est pas décidable ici : il vient d'une remédiation
    vérifiée (Q-CONTROL)."""
    finding = get_in_org(db, TechnicalFinding, finding_id, user.org_id)
    if body.status == FindingStatus.REMEDIATED:
        raise bad_request("Un constat n'est « corrigé » qu'après une remédiation vérifiée")
    if body.status in threat.DECIDED_STATUSES and not (body.note or "").strip():
        raise bad_request("Une justification est obligatoire pour cette décision")
    before = {"verification": finding.verification.value, "status": finding.status.value}
    if body.verification is not None:
        finding.verification = body.verification
    if body.status is not None:
        finding.status = body.status
    finding.decided_by = user.id
    finding.decision_note = body.note
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="finding.decision",
        entity_type="technical_finding", entity_id=finding.id,
        payload={"before": before, "verification": body.verification, "status": body.status},
        ip=client_ip(request),
    )  # fmt: skip
    db.commit()
    return finding
