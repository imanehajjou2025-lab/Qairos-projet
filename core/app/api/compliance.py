"""M10 Conformité : référentiels (lecture), contrôles, correspondances, évaluations, synthèse."""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.deps import CurrentOrg, CurrentUser, DbSession, client_ip, get_in_org, require_permission
from app.errors import conflict, not_found, unprocessable
from app.models import (
    AssessmentStatus,
    Control,
    ControlAssessment,
    ControlMapping,
    Evidence,
    Framework,
    MappingRelation,
    Requirement,
    RequirementApplicability,
    RequirementType,
    User,
)
from app.services import audit, compliance

router = APIRouter(tags=["conformité"])
Writer = Depends(require_permission("compliance.write"))


class FrameworkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    version: str
    source: str
    source_url: str | None
    license_note: str | None
    requirements_count: int = 0


class RequirementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    framework_id: uuid.UUID
    ref: str
    title: str
    short_text: str | None
    type: RequirementType
    source_verified: bool


class ControlIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    owner_id: uuid.UUID | None = None


class ControlOut(ControlIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: AssessmentStatus = AssessmentStatus.NOT_ASSESSED


class MappingIn(BaseModel):
    control_id: uuid.UUID
    requirement_id: uuid.UUID
    relation: MappingRelation = MappingRelation.EQUAL


class MappingOut(MappingIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


class ApplicabilityIn(BaseModel):
    applicable: bool
    justification: str | None = Field(default=None, max_length=2000)


class AssessmentIn(BaseModel):
    status: AssessmentStatus
    notes: str | None = Field(default=None, max_length=4000)
    evidence_id: uuid.UUID | None = None


@router.get("/frameworks", response_model=list[FrameworkOut])
def list_frameworks(db: DbSession, _: CurrentUser) -> list[dict[str, Any]]:
    """Référentiels communs (sources et versions tracées dans /reference-imports)."""
    counts = dict(
        db.execute(
            select(Requirement.framework_id, func.count()).group_by(Requirement.framework_id)
        ).all()
    )
    return [
        {**FrameworkOut.model_validate(f).model_dump(), "requirements_count": counts.get(f.id, 0)}
        for f in db.scalars(select(Framework).order_by(Framework.code, Framework.version))
    ]


@router.get("/frameworks/{framework_id}/requirements", response_model=list[RequirementOut])
def list_requirements(
    framework_id: uuid.UUID,
    db: DbSession,
    _: CurrentUser,
    type_: RequirementType | None = Query(None, alias="type"),
) -> list[Requirement]:
    if db.get(Framework, framework_id) is None:
        raise not_found()
    stmt = select(Requirement).where(Requirement.framework_id == framework_id)
    if type_:
        stmt = stmt.where(Requirement.type == type_)
    return list(db.scalars(stmt.order_by(Requirement.ref)))


@router.put("/requirements/{requirement_id}/applicability")
def set_applicability(
    requirement_id: uuid.UUID,
    body: ApplicabilityIn,
    request: Request,
    db: DbSession,
    user: User = Writer,
) -> dict[str, Any]:
    """Applicabilité propre à l'organisation ; une exclusion exige une justification."""
    if db.get(Requirement, requirement_id) is None:
        raise not_found()
    if not body.applicable and not (body.justification or "").strip():
        raise unprocessable("Une exigence non applicable doit être justifiée")
    row = db.scalar(
        select(RequirementApplicability).where(
            RequirementApplicability.org_id == user.org_id,
            RequirementApplicability.requirement_id == requirement_id,
        )
    )
    if row is None:
        row = RequirementApplicability(
            org_id=user.org_id, requirement_id=requirement_id, applicable=body.applicable
        )
        db.add(row)
    row.applicable, row.justification, row.decided_by = body.applicable, body.justification, user.id
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="requirement.applicability",
        entity_type="requirement",
        entity_id=requirement_id,
        payload={"applicable": body.applicable},
        ip=client_ip(request),
    )
    db.commit()
    return {
        "requirement_id": requirement_id,
        "applicable": row.applicable,
        "justification": row.justification,
    }


# --- Contrôles --------------------------------------------------------------------------


def _control_out(db: DbSession, controls: list[Control]) -> list[dict[str, Any]]:
    statuses = {
        a.control_id: a.status
        for a in db.scalars(
            select(ControlAssessment).where(
                ControlAssessment.control_id.in_([c.id for c in controls])
            )
        )
    }
    return [
        {
            **ControlOut.model_validate(c).model_dump(),
            "status": statuses.get(c.id, AssessmentStatus.NOT_ASSESSED),
        }
        for c in controls
    ]


@router.post("/controls", response_model=ControlOut, status_code=status.HTTP_201_CREATED)
def create_control(
    body: ControlIn, request: Request, db: DbSession, user: User = Writer
) -> Control:
    if db.scalar(select(Control).where(Control.org_id == user.org_id, Control.code == body.code)):
        raise conflict(f"Le contrôle « {body.code} » existe déjà")
    if body.owner_id:
        get_in_org(db, User, body.owner_id, user.org_id)
    control = Control(org_id=user.org_id, created_by=user.id, **body.model_dump())
    db.add(control)
    db.flush()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="control.create",
        entity_type="control",
        entity_id=control.id,
        ip=client_ip(request),
    )
    db.commit()
    return control


@router.get("/controls", response_model=list[ControlOut])
def list_controls(db: DbSession, org_id: CurrentOrg) -> list[dict[str, Any]]:
    return _control_out(
        db, list(db.scalars(select(Control).where(Control.org_id == org_id).order_by(Control.code)))
    )


@router.put("/controls/{control_id}/assessment", response_model=ControlOut)
def assess_control(
    control_id: uuid.UUID, body: AssessmentIn, request: Request, db: DbSession, user: User = Writer
) -> dict[str, Any]:
    control = get_in_org(db, Control, control_id, user.org_id)
    if body.evidence_id:
        get_in_org(db, Evidence, body.evidence_id, user.org_id)
    if (
        body.status == AssessmentStatus.COMPLIANT
        and not body.evidence_id
        and not (body.notes or "").strip()
    ):
        raise unprocessable("« Conforme » exige une preuve ou une justification")
    row = db.scalar(select(ControlAssessment).where(ControlAssessment.control_id == control.id))
    if row is None:
        row = ControlAssessment(
            org_id=user.org_id,
            control_id=control.id,
            status=body.status,
            assessed_at=datetime.now(UTC),
        )
        db.add(row)
    row.status, row.notes, row.evidence_id = body.status, body.notes, body.evidence_id
    row.assessed_by, row.assessed_at = user.id, datetime.now(UTC)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="control.assess",
        entity_type="control",
        entity_id=control.id,
        payload={"status": body.status.value},
        ip=client_ip(request),
    )
    db.commit()
    return _control_out(db, [control])[0]


# --- Correspondances -------------------------------------------------------------------


@router.post("/mappings", response_model=MappingOut, status_code=status.HTTP_201_CREATED)
def create_mapping(
    body: MappingIn, request: Request, db: DbSession, user: User = Writer
) -> ControlMapping:
    get_in_org(db, Control, body.control_id, user.org_id)
    if db.get(Requirement, body.requirement_id) is None:
        raise not_found()
    if db.scalar(
        select(ControlMapping).where(
            ControlMapping.control_id == body.control_id,
            ControlMapping.requirement_id == body.requirement_id,
        )
    ):
        raise conflict("Cette correspondance existe déjà")
    mapping = ControlMapping(org_id=user.org_id, **body.model_dump())
    db.add(mapping)
    db.flush()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="mapping.create",
        entity_type="control",
        entity_id=body.control_id,
        ip=client_ip(request),
    )
    db.commit()
    return mapping


@router.get("/mappings", response_model=list[MappingOut])
def list_mappings(
    db: DbSession, org_id: CurrentOrg, control_id: uuid.UUID | None = None
) -> list[ControlMapping]:
    stmt = select(ControlMapping).where(ControlMapping.org_id == org_id)
    if control_id:
        stmt = stmt.where(ControlMapping.control_id == control_id)
    return list(db.scalars(stmt))


@router.delete("/mappings/{mapping_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_mapping(
    mapping_id: uuid.UUID, request: Request, db: DbSession, user: User = Writer
) -> None:
    mapping = get_in_org(db, ControlMapping, mapping_id, user.org_id)
    db.delete(mapping)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="mapping.delete",
        entity_type="control",
        entity_id=mapping.control_id,
        ip=client_ip(request),
    )
    db.commit()


# --- Synthèse --------------------------------------------------------------------------


@router.get("/compliance/summary")
def compliance_summary(
    db: DbSession, org_id: CurrentOrg, framework_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    return compliance.summary(db, org_id, framework_id)


@router.get("/compliance/gaps")
def compliance_gaps(
    framework_id: uuid.UUID, db: DbSession, org_id: CurrentOrg
) -> list[dict[str, Any]]:
    if db.get(Framework, framework_id) is None:
        raise not_found()
    return compliance.gaps(db, org_id, framework_id)
