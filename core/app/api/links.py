"""Dépendances et flux entre actifs (cartographie M4)."""

import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.views import flow_out, flows_out
from app.deps import CartoWriter, CurrentOrg, DbSession, client_ip, get_in_org
from app.errors import unprocessable
from app.models import Asset, BusinessService, CryptoAsset, Dependency, Flow
from app.schemas.assets import DependencyCreate, DependencyOut, FlowCreate, FlowOut, FlowUpdate
from app.services import audit
from app.services.changes import apply_changes, snapshot
from app.services.persist import flush_or_conflict

dependencies_router = APIRouter(prefix="/dependencies", tags=["cartographie"])
flows_router = APIRouter(prefix="/flows", tags=["cartographie"])


def _active_asset(db: Session, asset_id: uuid.UUID, org_id: uuid.UUID) -> Asset:
    asset = get_in_org(db, Asset, asset_id, org_id)
    if asset.archived:
        raise unprocessable(f"L'actif « {asset.name} » est archivé")
    return asset


# --- Dépendances -----------------------------------------------------------------


@dependencies_router.get("", response_model=list[DependencyOut])
def list_dependencies(
    db: DbSession, org_id: CurrentOrg, asset_id: uuid.UUID | None = None
) -> list[Dependency]:
    stmt = select(Dependency).where(Dependency.org_id == org_id)
    if asset_id is not None:
        stmt = stmt.where(
            or_(Dependency.source_asset_id == asset_id, Dependency.target_asset_id == asset_id)
        )
    return list(db.scalars(stmt.order_by(Dependency.created_at, Dependency.id)))


@dependencies_router.post("", response_model=DependencyOut, status_code=status.HTTP_201_CREATED)
def create_dependency(
    body: DependencyCreate, request: Request, db: DbSession, user: CartoWriter
) -> Dependency:
    if body.source_asset_id == body.target_asset_id:
        raise unprocessable("Un actif ne peut pas dépendre de lui-même")
    source = _active_asset(db, body.source_asset_id, user.org_id)
    target = _active_asset(db, body.target_asset_id, user.org_id)
    dep = Dependency(org_id=user.org_id, **body.model_dump())
    db.add(dep)
    flush_or_conflict(db, "Cette dépendance existe déjà")
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="dependency.create",
        entity_type="dependency",
        entity_id=dep.id,
        payload={"source": source.name, "target": target.name, "kind": dep.kind},
        ip=client_ip(request),
    )
    db.commit()
    return dep


@dependencies_router.delete("/{dependency_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dependency(
    dependency_id: uuid.UUID, request: Request, db: DbSession, user: CartoWriter
) -> Response:
    dep = get_in_org(db, Dependency, dependency_id, user.org_id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="dependency.delete",
        entity_type="dependency",
        entity_id=dep.id,
        payload=snapshot(dep),
        ip=client_ip(request),
    )
    db.delete(dep)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Flux ------------------------------------------------------------------------


@flows_router.get("", response_model=list[FlowOut])
def list_flows(
    db: DbSession,
    org_id: CurrentOrg,
    asset_id: uuid.UUID | None = None,
    service_id: uuid.UUID | None = None,
) -> list[FlowOut]:
    stmt = select(Flow).where(Flow.org_id == org_id)
    if asset_id is not None:
        stmt = stmt.where(or_(Flow.source_asset_id == asset_id, Flow.target_asset_id == asset_id))
    if service_id is not None:
        stmt = stmt.where(Flow.service_id == service_id)
    return flows_out(db, org_id, db.scalars(stmt.order_by(Flow.created_at, Flow.id)))


@flows_router.post("", response_model=FlowOut, status_code=status.HTTP_201_CREATED)
def create_flow(body: FlowCreate, request: Request, db: DbSession, user: CartoWriter) -> FlowOut:
    if body.source_asset_id == body.target_asset_id:
        raise unprocessable("Un flux relie deux actifs différents")
    source = _active_asset(db, body.source_asset_id, user.org_id)
    target = _active_asset(db, body.target_asset_id, user.org_id)
    if body.service_id is not None:
        get_in_org(db, BusinessService, body.service_id, user.org_id)
    if body.crypto_asset_id is not None:
        get_in_org(db, CryptoAsset, body.crypto_asset_id, user.org_id)
    flow = Flow(org_id=user.org_id, **body.model_dump())
    db.add(flow)
    db.flush()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="flow.create",
        entity_type="flow",
        entity_id=flow.id,
        payload={
            "source": source.name,
            "target": target.name,
            "protocol": flow.protocol,
            "port": flow.port,
        },
        ip=client_ip(request),
    )
    db.commit()
    return flow_out(db, flow)


@flows_router.get("/{flow_id}", response_model=FlowOut)
def get_flow(flow_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> FlowOut:
    return flow_out(db, get_in_org(db, Flow, flow_id, org_id))


@flows_router.patch("/{flow_id}", response_model=FlowOut)
def update_flow(
    flow_id: uuid.UUID, body: FlowUpdate, request: Request, db: DbSession, user: CartoWriter
) -> FlowOut:
    flow = get_in_org(db, Flow, flow_id, user.org_id)
    if body.service_id is not None:
        get_in_org(db, BusinessService, body.service_id, user.org_id)
    if body.crypto_asset_id is not None:
        get_in_org(db, CryptoAsset, body.crypto_asset_id, user.org_id)
    diff = apply_changes(flow, body)
    if diff:
        audit.record(
            db,
            org_id=user.org_id,
            user_id=user.id,
            action="flow.update",
            entity_type="flow",
            entity_id=flow.id,
            payload=diff,
            ip=client_ip(request),
        )
        db.commit()
    return flow_out(db, flow)


@flows_router.delete("/{flow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_flow(flow_id: uuid.UUID, request: Request, db: DbSession, user: CartoWriter) -> Response:
    flow = get_in_org(db, Flow, flow_id, user.org_id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="flow.delete",
        entity_type="flow",
        entity_id=flow.id,
        payload=snapshot(flow),
        ip=client_ip(request),
    )
    db.delete(flow)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
