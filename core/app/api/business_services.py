import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from app.api.views import assets_out
from app.deps import CartoWriter, CurrentOrg, DbSession, client_ip, get_in_org
from app.errors import conflict, not_found, unprocessable
from app.models import Asset, BusinessService, ServiceAsset
from app.schemas.assets import AssetOut, ServiceAssetLink, ServiceCreate, ServiceOut, ServiceUpdate
from app.services import audit
from app.services.changes import apply_changes, snapshot
from app.services.persist import flush_or_conflict

router = APIRouter(prefix="/services", tags=["services métier"])
DUPLICATE = "Un service porte déjà ce nom"


@router.get("", response_model=list[ServiceOut])
def list_services(db: DbSession, org_id: CurrentOrg) -> list[BusinessService]:
    stmt = select(BusinessService).where(BusinessService.org_id == org_id)
    return list(db.scalars(stmt.order_by(BusinessService.name)))


@router.post("", response_model=ServiceOut, status_code=status.HTTP_201_CREATED)
def create_service(
    body: ServiceCreate, request: Request, db: DbSession, user: CartoWriter
) -> BusinessService:
    service = BusinessService(org_id=user.org_id, **body.model_dump())
    db.add(service)
    flush_or_conflict(db, DUPLICATE)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="service.create",
        entity_type="business_service",
        entity_id=service.id,
        payload=snapshot(service),
        ip=client_ip(request),
    )
    db.commit()
    return service


@router.get("/{service_id}", response_model=ServiceOut)
def get_service(service_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> BusinessService:
    return get_in_org(db, BusinessService, service_id, org_id)


@router.patch("/{service_id}", response_model=ServiceOut)
def update_service(
    service_id: uuid.UUID, body: ServiceUpdate, request: Request, db: DbSession, user: CartoWriter
) -> BusinessService:
    service = get_in_org(db, BusinessService, service_id, user.org_id)
    diff = apply_changes(service, body)
    if diff:
        flush_or_conflict(db, DUPLICATE)
        audit.record(
            db,
            org_id=user.org_id,
            user_id=user.id,
            action="service.update",
            entity_type="business_service",
            entity_id=service.id,
            payload=diff,
            ip=client_ip(request),
        )
        db.commit()
    return service


@router.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_service(
    service_id: uuid.UUID, request: Request, db: DbSession, user: CartoWriter
) -> Response:
    service = get_in_org(db, BusinessService, service_id, user.org_id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="service.delete",
        entity_type="business_service",
        entity_id=service.id,
        payload=snapshot(service),
        ip=client_ip(request),
    )
    db.delete(service)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Actifs qui supportent le service -------------------------------------------


@router.get("/{service_id}/assets", response_model=list[AssetOut])
def list_service_assets(service_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> list[AssetOut]:
    service = get_in_org(db, BusinessService, service_id, org_id)
    stmt = (
        select(Asset)
        .join(ServiceAsset, ServiceAsset.asset_id == Asset.id)
        .where(ServiceAsset.service_id == service.id, Asset.org_id == org_id)
        .order_by(Asset.name)
    )
    return assets_out(db, org_id, db.scalars(stmt))


@router.post(
    "/{service_id}/assets", response_model=list[AssetOut], status_code=status.HTTP_201_CREATED
)
def link_asset(
    service_id: uuid.UUID,
    body: ServiceAssetLink,
    request: Request,
    db: DbSession,
    user: CartoWriter,
) -> list[AssetOut]:
    service = get_in_org(db, BusinessService, service_id, user.org_id)
    asset = get_in_org(db, Asset, body.asset_id, user.org_id)
    if asset.archived:
        raise unprocessable("Impossible de lier un actif archivé")
    exists = db.scalar(
        select(ServiceAsset.id).where(
            ServiceAsset.service_id == service.id, ServiceAsset.asset_id == asset.id
        )
    )
    if exists is not None:
        raise conflict("Cet actif est déjà lié à ce service")
    db.add(ServiceAsset(org_id=user.org_id, service_id=service.id, asset_id=asset.id))
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="service.link_asset",
        entity_type="business_service",
        entity_id=service.id,
        payload={"asset_id": str(asset.id), "asset": asset.name},
        ip=client_ip(request),
    )
    db.commit()
    return list_service_assets(service.id, db, user.org_id)


@router.delete("/{service_id}/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def unlink_asset(
    service_id: uuid.UUID,
    asset_id: uuid.UUID,
    request: Request,
    db: DbSession,
    user: CartoWriter,
) -> Response:
    service = get_in_org(db, BusinessService, service_id, user.org_id)
    link = db.scalar(
        select(ServiceAsset).where(
            ServiceAsset.service_id == service.id,
            ServiceAsset.asset_id == asset_id,
            ServiceAsset.org_id == user.org_id,
        )
    )
    if link is None:
        raise not_found()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="service.unlink_asset",
        entity_type="business_service",
        entity_id=service.id,
        payload={"asset_id": str(asset_id)},
        ip=client_ip(request),
    )
    db.delete(link)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
