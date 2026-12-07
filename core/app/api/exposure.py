"""Surface d'attaque, logiciels, candidats (shadow IT), chemins et simulation d'isolement."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.deps import CartoWriter, CurrentOrg, DbSession, client_ip, get_in_org
from app.errors import not_found, unprocessable
from app.models import Asset, AssetType, Observation
from app.schemas.assets import AssetCreate, AssetOut
from app.services import assets as asset_svc
from app.services import exposure
from app.services.ingestion import active_assets, auto_match

router = APIRouter(tags=["collecte et cartographie"])


class ExposedServiceOut(BaseModel):
    observation_id: uuid.UUID
    asset_id: uuid.UUID | None
    asset_name: str | None
    target: str
    port: int | None
    protocol: str | None
    service: str | None
    product: str | None
    version: str | None
    first_seen: datetime
    last_seen: datetime
    declared: bool


class SoftwareOut(BaseModel):
    asset_id: uuid.UUID | None
    asset_name: str | None
    target: str
    product: str
    version: str | None
    cpe: list[str]
    evidence: str | None
    sources: list[str]
    last_seen: datetime


class CandidateOut(BaseModel):
    target: str
    target_kind: str
    observations: int
    types: list[str]
    ports: list[int]
    sources: list[str]
    last_seen: datetime


class PromoteCandidate(BaseModel):
    target: str = Field(min_length=1, max_length=253)
    name: str = Field(min_length=1, max_length=200)
    type: AssetType = AssetType.IT
    criticality: int = Field(default=2, ge=1, le=4)


class WhatIf(BaseModel):
    asset_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


@router.get("/exposure/services", response_model=list[ExposedServiceOut])
def exposed_services(
    db: DbSession, org_id: CurrentOrg, asset_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    """Services exposés observés ; `declared=false` : vus par un outil, absents de l'inventaire."""
    return exposure.exposed_services(db, org_id, asset_id)


@router.get("/software", response_model=list[SoftwareOut])
def software(
    db: DbSession, org_id: CurrentOrg, asset_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    return exposure.software_inventory(db, org_id, asset_id)


@router.get("/assets-candidates", response_model=list[CandidateOut])
def asset_candidates(db: DbSession, org_id: CurrentOrg) -> list[dict[str, Any]]:
    """Cibles observées sans actif correspondant : candidats à l'inventaire (shadow IT)."""
    return exposure.candidates(db, org_id)


@router.post("/assets-candidates/promote", response_model=AssetOut, status_code=201)
def promote_candidate(
    body: PromoteCandidate, request: Request, db: DbSession, user: CartoWriter
) -> Asset:
    """Crée l'actif (décision humaine) ; les observations existantes sont rattachées ensuite
    par le rapprochement habituel."""
    known = {c["target"]: c for c in exposure.candidates(db, user.org_id)}
    if body.target not in known:
        raise not_found()
    kind = known[body.target]["target_kind"]
    fields: dict[str, Any] = {"name": body.name, "type": body.type, "criticality": body.criticality}
    fields["ip" if kind == "ip" else "fqdn" if "." in body.target else "hostname"] = body.target
    asset = asset_svc.create_asset(db, AssetCreate(**fields), user, client_ip(request))
    # Rattache aux observations déjà reçues pour cette cible (rapprochement habituel).
    assets = active_assets(db, user.org_id)
    for obs in db.scalars(
        select(Observation).where(
            Observation.org_id == user.org_id, Observation.target == body.target
        )
    ):
        auto_match(db, obs, assets)
    db.commit()
    return asset


@router.get("/graph/paths")
def graph_paths(
    db: DbSession, org_id: CurrentOrg, source_id: uuid.UUID, target_id: uuid.UUID,
    max_depth: int = 6,
) -> dict[str, Any]:  # fmt: skip
    """Chemins orientés (dépendances et flux) entre deux actifs de l'organisation."""
    for asset_id in (source_id, target_id):
        get_in_org(db, Asset, asset_id, org_id)
    if source_id == target_id:
        raise unprocessable("La source et la cible doivent être différentes")
    paths = exposure.find_paths(db, org_id, source_id, target_id, min(max(max_depth, 1), 10))
    all_names = {a.id: a.name for a in db.scalars(select(Asset).where(Asset.org_id == org_id))}
    return {
        "source_id": source_id,
        "target_id": target_id,
        "paths": [[{"id": n, "name": all_names.get(n)} for n in p] for p in paths],
    }


@router.post("/graph/what-if")
def what_if(body: WhatIf, db: DbSession, org_id: CurrentOrg) -> dict[str, Any]:
    """Simulation (rien n'est modifié) : impact de l'isolement d'actifs sur les services."""
    for asset_id in body.asset_ids:
        get_in_org(db, Asset, asset_id, org_id)
    return exposure.what_if_isolate(db, org_id, set(body.asset_ids))
