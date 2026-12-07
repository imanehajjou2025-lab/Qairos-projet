"""M9 Risques : échelles, scénarios, risques, liens, projection, acceptation humaine."""

import uuid
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app.deps import CurrentOrg, DbSession, client_ip, get_in_org, require_permission
from app.engines.risk import MethodError, validate_bands
from app.errors import bad_request, conflict, unprocessable
from app.models import (
    Asset,
    BusinessService,
    Control,
    Risk,
    RiskLink,
    RiskScenario,
    RiskSettings,
    RiskStatus,
    RiskTreatment,
    TechnicalFinding,
    User,
)
from app.services import audit, events
from app.services import risk as svc

router = APIRouter(tags=["risques"])
Writer = Depends(require_permission("risk.write"))
Acceptor = Depends(require_permission("risk.accept"))
Scale = Field(ge=1, le=5)


class SettingsIn(BaseModel):
    likelihood_labels: list[str] = Field(min_length=5, max_length=5)
    impact_labels: list[str] = Field(min_length=5, max_length=5)
    bands: list[dict[str, Any]]
    acceptance_max_level: int = Field(ge=1, le=25)


class ScenarioIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    ebios_ref: str | None = Field(default=None, max_length=100)
    threat: str | None = Field(default=None, max_length=300)


class ScenarioOut(ScenarioIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


class RiskIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=8000)
    scenario_id: uuid.UUID | None = None
    likelihood: int = Scale
    impact: int = Scale
    residual_likelihood: int | None = Field(default=None, ge=1, le=5)
    residual_impact: int | None = Field(default=None, ge=1, le=5)
    treatment: RiskTreatment | None = None
    owner_id: uuid.UUID | None = None
    review_date: date | None = None

    @model_validator(mode="after")
    def _residual_pair(self) -> "RiskIn":
        if (self.residual_likelihood is None) != (self.residual_impact is None):
            raise ValueError("Le risque résiduel exige vraisemblance et impact ensemble")
        return self


class RiskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=300)
    description: str | None = None
    scenario_id: uuid.UUID | None = None
    likelihood: int | None = Field(default=None, ge=1, le=5)
    impact: int | None = Field(default=None, ge=1, le=5)
    residual_likelihood: int | None = Field(default=None, ge=1, le=5)
    residual_impact: int | None = Field(default=None, ge=1, le=5)
    treatment: RiskTreatment | None = None
    owner_id: uuid.UUID | None = None
    review_date: date | None = None
    status: RiskStatus | None = None


class RiskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    scenario_id: uuid.UUID | None
    likelihood: int
    impact: int
    level: int
    band: str
    residual_likelihood: int | None
    residual_impact: int | None
    residual_level: int | None
    residual_band: str | None
    status: RiskStatus
    treatment: RiskTreatment | None
    owner_id: uuid.UUID | None
    source: str
    review_date: date | None
    accepted_by: uuid.UUID | None
    accepted_at: datetime | None
    acceptance_note: str | None
    created_at: datetime


class LinkIn(BaseModel):
    asset_id: uuid.UUID | None = None
    service_id: uuid.UUID | None = None
    finding_id: uuid.UUID | None = None
    control_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _one(self) -> "LinkIn":
        if (
            sum(
                v is not None
                for v in (self.asset_id, self.service_id, self.finding_id, self.control_id)
            )
            != 1
        ):
            raise ValueError(
                "Un lien porte exactement une cible (actif, service, constat ou contrôle)"
            )
        return self


class LinkOut(LinkIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


class AcceptIn(BaseModel):
    note: str = Field(min_length=5, max_length=4000)


# --- Méthode ---------------------------------------------------------------------------


@router.get("/risk-settings")
def get_settings_(db: DbSession, org_id: CurrentOrg) -> dict[str, Any]:
    return svc.settings_view(db, org_id)


@router.put("/risk-settings")
def put_settings(
    body: SettingsIn,
    request: Request,
    db: DbSession,
    user: User = Depends(require_permission("risk.accept")),
) -> dict[str, Any]:
    """Échelles et seuils : décision de gouvernance (RSSI / direction). Les niveaux existants
    sont recalculés pour rester cohérents avec les nouvelles bandes."""
    try:
        bands = validate_bands(body.bands)
    except MethodError as exc:
        raise unprocessable(str(exc)) from exc
    row = db.scalar(select(RiskSettings).where(RiskSettings.org_id == user.org_id))
    if row is None:
        row = RiskSettings(org_id=user.org_id, likelihood_labels=[], impact_labels=[], bands=[])
        db.add(row)
    row.likelihood_labels, row.impact_labels = body.likelihood_labels, body.impact_labels
    row.bands, row.acceptance_max_level, row.changed_by = bands, body.acceptance_max_level, user.id
    db.flush()
    for risk in db.scalars(select(Risk).where(Risk.org_id == user.org_id)):
        svc.compute_levels(db, user.org_id, risk)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="risk.settings_changed",
        payload={"bands": bands},
        ip=client_ip(request),
    )
    db.commit()
    return svc.settings_view(db, user.org_id)


# --- Scénarios -------------------------------------------------------------------------


@router.get("/risk-scenarios", response_model=list[ScenarioOut])
def list_scenarios(db: DbSession, org_id: CurrentOrg) -> list[RiskScenario]:
    return list(
        db.scalars(
            select(RiskScenario).where(RiskScenario.org_id == org_id).order_by(RiskScenario.name)
        )
    )


@router.post("/risk-scenarios", response_model=ScenarioOut, status_code=status.HTTP_201_CREATED)
def create_scenario(
    body: ScenarioIn, request: Request, db: DbSession, user: User = Writer
) -> RiskScenario:
    scenario = RiskScenario(org_id=user.org_id, created_by=user.id, **body.model_dump())
    db.add(scenario)
    db.flush()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="risk_scenario.create",
        entity_type="risk_scenario",
        entity_id=scenario.id,
        ip=client_ip(request),
    )
    db.commit()
    return scenario


@router.post("/risk-scenarios/defaults", response_model=list[ScenarioOut], status_code=201)
def seed_default_scenarios(
    request: Request, db: DbSession, user: User = Writer
) -> list[RiskScenario]:
    """Ajoute les scénarios de départ absents (dont « harvest now, decrypt later »)."""
    have = set(db.scalars(select(RiskScenario.name).where(RiskScenario.org_id == user.org_id)))
    added = []
    for name, description, threat in svc.DEFAULT_SCENARIOS:
        if name not in have:
            s = RiskScenario(
                org_id=user.org_id,
                created_by=user.id,
                name=name,
                description=description,
                threat=threat,
            )
            db.add(s)
            added.append(s)
    db.flush()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="risk_scenario.defaults",
        payload={"added": len(added)},
        ip=client_ip(request),
    )
    db.commit()
    return added


# --- Risques ---------------------------------------------------------------------------


def _check_refs(db: DbSession, org_id: uuid.UUID, data: dict[str, Any]) -> None:
    if data.get("scenario_id"):
        get_in_org(db, RiskScenario, data["scenario_id"], org_id)
    if data.get("owner_id"):
        get_in_org(db, User, data["owner_id"], org_id)


@router.post("/risks", response_model=RiskOut, status_code=status.HTTP_201_CREATED)
def create_risk(body: RiskIn, request: Request, db: DbSession, user: User = Writer) -> Risk:
    data = body.model_dump()
    _check_refs(db, user.org_id, data)
    risk = Risk(org_id=user.org_id, created_by=user.id, level=0, band="", **data)
    svc.compute_levels(db, user.org_id, risk)
    db.add(risk)
    db.flush()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="risk.create",
        entity_type="risk",
        entity_id=risk.id,
        payload={"level": risk.level},
        ip=client_ip(request),
    )
    events.emit(db, user.org_id, "risk.created", "risk", risk.id)
    db.commit()
    return risk


@router.get("/risks", response_model=list[RiskOut])
def list_risks(
    db: DbSession,
    org_id: CurrentOrg,
    status_: RiskStatus | None = None,
    min_level: int | None = None,
) -> list[Risk]:
    stmt = select(Risk).where(Risk.org_id == org_id)
    if status_:
        stmt = stmt.where(Risk.status == status_)
    if min_level:
        stmt = stmt.where(Risk.level >= min_level)
    return list(db.scalars(stmt.order_by(Risk.level.desc(), Risk.title)))


@router.get("/risks/suggestions")
def risk_suggestions(db: DbSession, org_id: CurrentOrg) -> list[dict[str, Any]]:
    """Propositions de risques à créer (jamais créées automatiquement)."""
    return svc.suggestions(db, org_id)


@router.get("/risks/{risk_id}", response_model=RiskOut)
def get_risk(risk_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> Risk:
    return get_in_org(db, Risk, risk_id, org_id)


@router.patch("/risks/{risk_id}", response_model=RiskOut)
def update_risk(
    risk_id: uuid.UUID, body: RiskUpdate, request: Request, db: DbSession, user: User = Writer
) -> Risk:
    risk = get_in_org(db, Risk, risk_id, user.org_id)
    data = body.model_dump(exclude_unset=True)
    if data.get("status") == RiskStatus.ACCEPTED:
        raise bad_request("L'acceptation d'un risque passe par POST /risks/{id}/accept")
    for non_null in ("title", "likelihood", "impact", "status"):
        if non_null in data and data[non_null] is None:
            data.pop(non_null)
    _check_refs(db, user.org_id, data)
    for key, value in data.items():
        setattr(risk, key, value)
    if (risk.residual_likelihood is None) != (risk.residual_impact is None):
        raise unprocessable("Le risque résiduel exige vraisemblance et impact ensemble")
    svc.compute_levels(db, user.org_id, risk)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="risk.update",
        entity_type="risk",
        entity_id=risk.id,
        payload={k: str(v) for k, v in data.items()},
        ip=client_ip(request),
    )
    db.commit()
    return risk


@router.post("/risks/{risk_id}/accept", response_model=RiskOut)
def accept_risk(
    risk_id: uuid.UUID, body: AcceptIn, request: Request, db: DbSession, user: User = Acceptor
) -> Risk:
    """Acceptation : décision humaine, tracée et motivée (jamais faite par un compte de service)."""
    risk = get_in_org(db, Risk, risk_id, user.org_id)
    if risk.status == RiskStatus.ACCEPTED:
        raise conflict("Ce risque est déjà accepté")
    limit = svc.settings_view(db, user.org_id)["acceptance_max_level"]
    level = risk.residual_level or risk.level
    if level > limit:
        raise conflict(
            f"Niveau {level} au-dessus du seuil d'acceptation ({limit}) : "
            "traiter le risque ou revoir le seuil"
        )
    risk.status, risk.treatment = RiskStatus.ACCEPTED, RiskTreatment.ACCEPT
    risk.accepted_by, risk.accepted_at, risk.acceptance_note = user.id, svc.now(), body.note
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="risk.accept",
        entity_type="risk",
        entity_id=risk.id,
        payload={"level": level},
        ip=client_ip(request),
    )
    events.emit(db, user.org_id, "risk.accepted", "risk", risk.id)
    db.commit()
    return risk


@router.get("/risks/{risk_id}/projection")
def risk_projection(
    risk_id: uuid.UUID, db: DbSession, org_id: CurrentOrg, years: int = 10
) -> dict[str, Any]:
    risk = get_in_org(db, Risk, risk_id, org_id)
    return svc.projection(db, org_id, risk, min(max(years, 1), 30))


# --- Liens -----------------------------------------------------------------------------


@router.post("/risks/{risk_id}/links", response_model=LinkOut, status_code=status.HTTP_201_CREATED)
def add_link(
    risk_id: uuid.UUID, body: LinkIn, request: Request, db: DbSession, user: User = Writer
) -> RiskLink:
    risk = get_in_org(db, Risk, risk_id, user.org_id)
    for field, model in (
        ("asset_id", Asset),
        ("service_id", BusinessService),
        ("finding_id", TechnicalFinding),
        ("control_id", Control),
    ):
        if getattr(body, field):
            get_in_org(db, model, getattr(body, field), user.org_id)
    link = RiskLink(org_id=user.org_id, risk_id=risk.id, **body.model_dump())
    db.add(link)
    db.flush()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="risk.link",
        entity_type="risk",
        entity_id=risk.id,
        payload=body.model_dump(mode="json", exclude_none=True),
        ip=client_ip(request),
    )
    db.commit()
    return link


@router.get("/risks/{risk_id}/links", response_model=list[LinkOut])
def list_links(risk_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> list[RiskLink]:
    risk = get_in_org(db, Risk, risk_id, org_id)
    return list(db.scalars(select(RiskLink).where(RiskLink.risk_id == risk.id)))


@router.delete("/risks/{risk_id}/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(
    risk_id: uuid.UUID, link_id: uuid.UUID, request: Request, db: DbSession, user: User = Writer
) -> None:
    risk = get_in_org(db, Risk, risk_id, user.org_id)
    link = get_in_org(db, RiskLink, link_id, user.org_id)
    if link.risk_id != risk.id:
        from app.errors import not_found

        raise not_found()
    db.delete(link)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="risk.unlink",
        entity_type="risk",
        entity_id=risk.id,
        ip=client_ip(request),
    )
    db.commit()
