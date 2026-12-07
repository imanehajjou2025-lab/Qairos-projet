"""M11 Audit : missions, tests, constats, comparaison initial / final. Un constat d'audit peut
donner lieu à une remédiation (Q-CONTROL)."""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import CurrentOrg, DbSession, client_ip, get_in_org, require_permission
from app.errors import conflict, unprocessable
from app.models import (
    AuditFinding,
    AuditMission,
    AuditTest,
    Control,
    MissionStatus,
    Remediation,
    TestResult,
    User,
)
from app.services import audit, remediation

router = APIRouter(prefix="/audits", tags=["audit"])
Auditor = Depends(require_permission("audit.write"))
Severity = "^(low|medium|high|critical)$"


class MissionIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    template: str = Field(default="standard", pattern="^(standard|pqc_readiness)$")
    campaign: str = Field(default="periodic", pattern="^(initial|final|periodic)$")
    scope_note: str | None = Field(default=None, max_length=4000)
    lead_auditor_id: uuid.UUID | None = None


class MissionOut(MissionIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: MissionStatus
    completed_at: datetime | None


class TestIn(BaseModel):
    criterion: str = Field(min_length=3, max_length=500)
    control_id: uuid.UUID | None = None


class TestUpdate(BaseModel):
    result: TestResult
    notes: str | None = Field(default=None, max_length=4000)


class TestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    mission_id: uuid.UUID
    control_id: uuid.UUID | None
    criterion: str
    result: TestResult
    notes: str | None


class FindingIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    severity: str = Field(pattern=Severity)
    description: str | None = Field(default=None, max_length=8000)
    test_id: uuid.UUID | None = None


class FindingOut(FindingIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    mission_id: uuid.UUID
    status: str


# Gabarits : critères de départ propres (sans reproduire de texte normatif).
TEMPLATES = {
    "pqc_readiness": [
        "Inventaire cryptographique à jour (CBOM)",
        "Algorithmes vulnérables au quantique identifiés par système",
        "Durée de confidentialité définie pour chaque service",
        "Plan de migration vers la cryptographie post-quantique approuvé",
        "Agilité cryptographique : changement d'algorithme sans refonte",
    ],
    "standard": [],
}


@router.post("", response_model=MissionOut, status_code=status.HTTP_201_CREATED)
def create_mission(
    body: MissionIn, request: Request, db: DbSession, user: User = Auditor
) -> AuditMission:
    if body.lead_auditor_id:
        get_in_org(db, User, body.lead_auditor_id, user.org_id)
    mission = AuditMission(org_id=user.org_id, created_by=user.id, **body.model_dump())
    db.add(mission)
    db.flush()
    for criterion in TEMPLATES[body.template]:
        db.add(AuditTest(org_id=user.org_id, mission_id=mission.id, criterion=criterion))
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="audit.create",
        entity_type="audit_mission",
        entity_id=mission.id,
        ip=client_ip(request),
    )
    db.commit()
    return mission


@router.get("", response_model=list[MissionOut])
def list_missions(db: DbSession, org_id: CurrentOrg) -> list[AuditMission]:
    return list(
        db.scalars(
            select(AuditMission)
            .where(AuditMission.org_id == org_id)
            .order_by(AuditMission.created_at.desc())
        )
    )


@router.get("/compare")
def compare(
    initial_id: uuid.UUID, final_id: uuid.UUID, db: DbSession, org_id: CurrentOrg
) -> dict[str, Any]:
    """Compare deux campagnes : constats résolus, persistants, nouveaux (par titre)."""
    a, b = (get_in_org(db, AuditMission, i, org_id) for i in (initial_id, final_id))

    def titles(m: AuditMission) -> dict[str, AuditFinding]:
        return {
            f.title.strip().lower(): f
            for f in db.scalars(select(AuditFinding).where(AuditFinding.mission_id == m.id))
        }

    before, after = titles(a), titles(b)
    return {
        "initial": {"id": a.id, "name": a.name, "findings": len(before)},
        "final": {"id": b.id, "name": b.name, "findings": len(after)},
        "resolved": sorted(before[k].title for k in before.keys() - after.keys()),
        "persistent": sorted(after[k].title for k in before.keys() & after.keys()),
        "new": sorted(after[k].title for k in after.keys() - before.keys()),
    }


@router.get("/{mission_id}", response_model=MissionOut)
def get_mission(mission_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> AuditMission:
    return get_in_org(db, AuditMission, mission_id, org_id)


@router.post("/{mission_id}/start", response_model=MissionOut)
def start(mission_id: uuid.UUID, db: DbSession, user: User = Auditor) -> AuditMission:
    m = get_in_org(db, AuditMission, mission_id, user.org_id)
    if m.status != MissionStatus.DRAFT:
        raise conflict("Cette mission est déjà démarrée")
    m.status = MissionStatus.IN_PROGRESS
    db.commit()
    return m


@router.post("/{mission_id}/complete", response_model=MissionOut)
def complete(
    mission_id: uuid.UUID, request: Request, db: DbSession, user: User = Auditor
) -> AuditMission:
    m = get_in_org(db, AuditMission, mission_id, user.org_id)
    if m.status != MissionStatus.IN_PROGRESS:
        raise conflict("Seule une mission en cours peut être clôturée")
    pending = db.scalar(
        select(AuditTest.id)
        .where(AuditTest.mission_id == m.id, AuditTest.result == TestResult.PENDING)
        .limit(1)
    )
    if pending:
        raise conflict("Tous les tests doivent avoir un résultat avant la clôture")
    m.status, m.completed_at = MissionStatus.COMPLETED, datetime.now(UTC)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="audit.complete",
        entity_type="audit_mission",
        entity_id=m.id,
        ip=client_ip(request),
    )
    db.commit()
    return m


def _open_mission(db: DbSession, mission_id: uuid.UUID, org_id: uuid.UUID) -> AuditMission:
    m = get_in_org(db, AuditMission, mission_id, org_id)
    if m.status == MissionStatus.COMPLETED:
        raise conflict("Mission clôturée : lecture seule")
    return m


@router.post("/{mission_id}/tests", response_model=TestOut, status_code=status.HTTP_201_CREATED)
def add_test(mission_id: uuid.UUID, body: TestIn, db: DbSession, user: User = Auditor) -> AuditTest:
    m = _open_mission(db, mission_id, user.org_id)
    if body.control_id:
        get_in_org(db, Control, body.control_id, user.org_id)
    test = AuditTest(org_id=user.org_id, mission_id=m.id, **body.model_dump())
    db.add(test)
    db.commit()
    return test


@router.get("/{mission_id}/tests", response_model=list[TestOut])
def list_tests(mission_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> list[AuditTest]:
    m = get_in_org(db, AuditMission, mission_id, org_id)
    return list(
        db.scalars(
            select(AuditTest).where(AuditTest.mission_id == m.id).order_by(AuditTest.created_at)
        )
    )


@router.patch("/{mission_id}/tests/{test_id}", response_model=TestOut)
def record_result(
    mission_id: uuid.UUID,
    test_id: uuid.UUID,
    body: TestUpdate,
    request: Request,
    db: DbSession,
    user: User = Auditor,
) -> AuditTest:
    m = _open_mission(db, mission_id, user.org_id)
    test = get_in_org(db, AuditTest, test_id, user.org_id)
    if test.mission_id != m.id:
        from app.errors import not_found

        raise not_found()
    if body.result == TestResult.FAIL and not (body.notes or "").strip():
        raise unprocessable("Un test en échec doit être motivé")
    test.result, test.notes, test.tested_by = body.result, body.notes, user.id
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="audit.test_result",
        entity_type="audit_test",
        entity_id=test.id,
        payload={"result": body.result.value},
        ip=client_ip(request),
    )
    db.commit()
    return test


@router.post(
    "/{mission_id}/findings", response_model=FindingOut, status_code=status.HTTP_201_CREATED
)
def add_finding(
    mission_id: uuid.UUID, body: FindingIn, request: Request, db: DbSession, user: User = Auditor
) -> AuditFinding:
    m = _open_mission(db, mission_id, user.org_id)
    if body.test_id:
        get_in_org(db, AuditTest, body.test_id, user.org_id)
    f = AuditFinding(org_id=user.org_id, mission_id=m.id, created_by=user.id, **body.model_dump())
    db.add(f)
    db.flush()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="audit.finding",
        entity_type="audit_finding",
        entity_id=f.id,
        ip=client_ip(request),
    )
    db.commit()
    return f


@router.get("/{mission_id}/findings", response_model=list[FindingOut])
def list_findings(mission_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> list[AuditFinding]:
    m = get_in_org(db, AuditMission, mission_id, org_id)
    return list(
        db.scalars(
            select(AuditFinding)
            .where(AuditFinding.mission_id == m.id)
            .order_by(AuditFinding.created_at)
        )
    )


@router.post("/{mission_id}/findings/{finding_id}/remediation", status_code=201)
def finding_to_remediation(
    mission_id: uuid.UUID,
    finding_id: uuid.UUID,
    request: Request,
    db: DbSession,
    user: User = Auditor,
) -> dict[str, Any]:
    """Ouvre une remédiation (état « applicable ») pour un constat d'audit."""
    get_in_org(db, AuditMission, mission_id, user.org_id)
    f = get_in_org(db, AuditFinding, finding_id, user.org_id)
    if f.mission_id != mission_id:
        from app.errors import not_found

        raise not_found()
    r = Remediation(
        org_id=user.org_id,
        created_by=user.id,
        title=f.title,
        description=f.description,
        audit_finding_id=f.id,
    )
    db.add(r)
    db.flush()
    remediation.log(db, r, "create", user, audit_finding_id=str(f.id))
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="remediation.create",
        entity_type="remediation",
        entity_id=r.id,
        ip=client_ip(request),
    )
    db.commit()
    return {"remediation_id": r.id, "status": r.status.value}
