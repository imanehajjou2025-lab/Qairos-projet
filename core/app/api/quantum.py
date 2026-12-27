"""Q-CLOCK : hypothèses, estimations de migration, évaluations et horloge par actif."""

import uuid
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import (
    CartoWriter,
    Collector,
    CurrentOrg,
    DbSession,
    client_ip,
    get_in_org,
    require_permission,
)
from app.engines.quantum.risk_engine import ParameterError
from app.errors import unprocessable
from app.models import Asset, MigrationEstimate, QuantumAssessment, Task, TaskStatus, User
from app.schemas.crypto import TaskOut
from app.services import audit
from app.services import quantum as svc

router = APIRouter(prefix="/quantum", tags=["Q-CLOCK"])
Manager = Depends(require_permission("quantum.manage"))


class ParametersOut(BaseModel):
    version: int
    z_cdf: dict[str, float]
    threshold: float
    runs: int
    seed: int
    is_default: bool
    justification: str | None


class ParametersIn(BaseModel):
    z_cdf: dict[str, float] = Field(min_length=2, max_length=20)
    threshold: float = Field(gt=0, lt=1)
    runs: int = Field(ge=1000, le=200000)
    seed: int = Field(ge=0, le=2**31 - 1)
    justification: str = Field(min_length=5, max_length=1000)


class RangeIn(BaseModel):
    min: float = Field(ge=0, le=60)
    max: float = Field(gt=0, le=60)


class CapacityIn(BaseModel):
    min: float = Field(gt=0, le=1)
    mode: float = Field(gt=0, le=1)
    max: float = Field(gt=0, le=1)


class UncertaintyIn(BaseModel):
    """Incertitudes d'expert (lois triangulaires). Le mode de Y est `years`, celui de X est la
    durée de confidentialité propagée ; la capacité est la part de ressources disponibles."""

    y: RangeIn | None = None
    x: RangeIn | None = None
    capacity: CapacityIn | None = None


class EstimateIn(BaseModel):
    years: float = Field(gt=0, le=30)
    blocking_dependencies: list[str] = Field(default_factory=list, max_length=50)
    note: str | None = Field(default=None, max_length=1000)
    uncertainty: UncertaintyIn | None = None


class EstimateOut(EstimateIn):
    model_config = ConfigDict(from_attributes=True)

    asset_id: uuid.UUID


class AssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    asset_id: uuid.UUID
    asset_name: str | None = None
    vulnerable: bool
    x_years: float
    y_years: float
    y_source: str
    p_exposure: float
    d_star_years: float | None
    deadline_date: date | None
    late: bool
    state: str
    priority_score: float
    parameters_version: int
    details: dict[str, Any]
    computed_at: datetime


@router.get("/parameters", response_model=ParametersOut)
def get_parameters(db: DbSession, org_id: CurrentOrg) -> dict[str, Any]:
    return svc.parameters_view(db, org_id)


@router.put("/parameters", response_model=ParametersOut)
def put_parameters(
    body: ParametersIn, request: Request, db: DbSession, user: User = Manager
) -> dict[str, Any]:
    """Nouvelle version des hypothèses (l'ancienne est conservée, la justification est exigée)."""
    try:
        row = svc.set_parameters(
            db, user.org_id, user.id, body.z_cdf, body.threshold, body.runs, body.seed,
            body.justification,
        )  # fmt: skip
    except ParameterError as exc:
        raise unprocessable(str(exc)) from exc
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="quantum.parameters_changed",
        entity_type="quantum_parameters", entity_id=row.id,
        payload={"version": row.version, "threshold": row.threshold, "runs": row.runs},
        ip=client_ip(request),
    )  # fmt: skip
    db.commit()
    return svc.parameters_view(db, user.org_id)


@router.put("/migration-estimates/{asset_id}", response_model=EstimateOut)
def put_estimate(
    asset_id: uuid.UUID, body: EstimateIn, request: Request, db: DbSession, user: CartoWriter
) -> MigrationEstimate:
    get_in_org(db, Asset, asset_id, user.org_id)
    est = db.scalar(select(MigrationEstimate).where(MigrationEstimate.asset_id == asset_id))
    if est is None:
        est = MigrationEstimate(org_id=user.org_id, asset_id=asset_id, years=body.years)
        db.add(est)
    est.years, est.blocking_dependencies, est.note = (
        body.years,
        body.blocking_dependencies,
        body.note,
    )
    spec = body.uncertainty.model_dump(exclude_none=True) if body.uncertainty else None
    try:  # valide les lois (min ≤ mode ≤ max) avant d'enregistrer
        svc.build_uncertainty(spec, x=0, y=body.years)
    except ParameterError as exc:
        raise unprocessable(str(exc)) from exc
    est.uncertainty = spec or None
    est.set_by = user.id
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="quantum.estimate_set",
        entity_type="asset", entity_id=asset_id, payload={"years": body.years},
        ip=client_ip(request),
    )  # fmt: skip
    db.commit()
    return est


@router.get("/migration-estimates", response_model=list[EstimateOut])
def list_estimates(db: DbSession, org_id: CurrentOrg) -> list[MigrationEstimate]:
    return list(db.scalars(select(MigrationEstimate).where(MigrationEstimate.org_id == org_id)))


@router.post("/assess", response_model=TaskOut, status_code=status.HTTP_202_ACCEPTED)
def assess(request: Request, db: DbSession, user: Collector) -> Task:
    """Lance l'évaluation (202 + tâche). Mêmes données et mêmes hypothèses : même résultat."""
    task = Task(org_id=user.org_id, kind="quantum_assess", status=TaskStatus.PENDING,
                created_by=user.id, params={})  # fmt: skip
    db.add(task)
    db.flush()
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="quantum.assess_requested",
        entity_type="task", entity_id=task.id, ip=client_ip(request),
    )  # fmt: skip
    db.commit()
    from app.tasks.quantum import quantum_assess

    quantum_assess.delay(str(task.id))
    db.refresh(task)
    return task


def _out(db: DbSession, rows: list[QuantumAssessment]) -> list[dict[str, Any]]:
    names = {
        a.id: a.name
        for a in db.scalars(select(Asset).where(Asset.id.in_([r.asset_id for r in rows])))
    }
    out = []
    for r in rows:
        item = AssessmentOut.model_validate(r)
        item.asset_name = names.get(r.asset_id)
        out.append(item.model_dump())
    return out


@router.get("/assessments", response_model=list[AssessmentOut])
def list_assessments(
    db: DbSession,
    org_id: CurrentOrg,
    late: bool | None = None,
    state: str | None = None,
    include_resolved: bool = False,
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict[str, Any]]:
    stmt = select(QuantumAssessment).where(QuantumAssessment.org_id == org_id)
    if not include_resolved:  # actifs corrigés (plus vulnérables) : sur demande seulement
        stmt = stmt.where(QuantumAssessment.vulnerable.is_(True))
    if late is not None:
        stmt = stmt.where(QuantumAssessment.late.is_(late))
    if state:
        stmt = stmt.where(QuantumAssessment.state == state)
    stmt = stmt.order_by(QuantumAssessment.priority_score.desc(), QuantumAssessment.asset_id)
    return _out(db, list(db.scalars(stmt.limit(limit))))


@router.get("/clock/{asset_id}", response_model=AssessmentOut)
def clock(asset_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> dict[str, Any]:
    """Horloge d'un actif : « il reste N ans pour commencer la migration »."""
    get_in_org(db, Asset, asset_id, org_id)
    row = db.scalar(select(QuantumAssessment).where(QuantumAssessment.asset_id == asset_id))
    if row is None:
        from app.errors import not_found

        raise not_found()
    return _out(db, [row])[0]


# --- Scénarios « et si » (aucune écriture) ---------------------------------------------------


class ScenarioIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    y_factor: float = Field(default=1.0, gt=0, le=5)  # ex. 0,6 = migration hybride plus rapide
    start_delay_years: float = Field(default=0.0, ge=0, le=30)  # début de migration différé
    capacity: CapacityIn | None = None  # ressources disponibles dans ce scénario
    y: RangeIn | None = None  # incertitude sur Y propre au scénario


class WhatIfIn(BaseModel):
    asset_ids: list[uuid.UUID] | None = Field(default=None, max_length=200)
    scenarios: list[ScenarioIn] = Field(min_length=1, max_length=8)


@router.post("/what-if")
def what_if(body: WhatIfIn, db: DbSession, user: CartoWriter) -> dict[str, Any]:
    """Compare des scénarios de transition (durée, ressources, report du début) sur les actifs
    vulnérables. Calcul analytique si tout est déterministe, Monte Carlo sinon ; rien n'est
    enregistré."""
    try:
        return svc.what_if(
            db,
            user.org_id,
            body.asset_ids,
            [s.model_dump(exclude_none=True) for s in body.scenarios],
        )
    except ParameterError as exc:
        raise unprocessable(str(exc)) from exc


class ScaleIn(BaseModel):
    min: float = Field(gt=0.1, le=5)
    mode: float = Field(gt=0.1, le=5)
    max: float = Field(gt=0.1, le=5)


class PortfolioIn(BaseModel):
    asset_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)
    teams: int = Field(default=1, ge=1, le=50)  # équipes de migration en parallèle
    cdf_scale: ScaleIn | None = None  # incertitude sur la CDF de Z (facteur d'échelle)
    y_spread: float = Field(default=0.0, ge=0, le=0.9)  # incertitude relative sur chaque Y


@router.post("/portfolio")
def portfolio(body: PortfolioIn, db: DbSession, user: CartoWriter) -> dict[str, Any]:
    """Simulation du portefeuille : une équipe partagée traite les actifs par priorité, un seul Z
    pour tous (exposition corrélée), CDF incertaine. Rien n'est enregistré."""
    try:
        return svc.portfolio(
            db, user.org_id, body.asset_ids, teams=body.teams,
            cdf_scale=(
                {"low": body.cdf_scale.min, "mode": body.cdf_scale.mode, "high": body.cdf_scale.max}
                if body.cdf_scale else None
            ),
            y_spread=body.y_spread,
        )  # fmt: skip
    except ParameterError as exc:
        raise unprocessable(str(exc)) from exc
