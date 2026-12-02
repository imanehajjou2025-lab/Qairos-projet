import uuid

from fastapi import APIRouter, File, Query, Request, Response, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.api.views import asset_out, assets_out
from app.deps import CartoWriter, CurrentOrg, DbSession, client_ip, get_in_org
from app.errors import conflict, unprocessable
from app.models import Asset, AssetHistory, AssetType
from app.schemas.assets import (
    AssetCreate,
    AssetHistoryOut,
    AssetOut,
    AssetUpdate,
    ConfidentialityOut,
    ImportReport,
)
from app.services import asset_import
from app.services.assets import DUPLICATE_NAME, create_asset, update_asset
from app.services.propagation import Explanation, explain_asset

router = APIRouter(prefix="/assets", tags=["actifs"])


@router.get("", response_model=list[AssetOut])
def list_assets(
    db: DbSession,
    org_id: CurrentOrg,
    type: AssetType | None = None,
    zone_id: uuid.UUID | None = None,
    internet_exposed: bool | None = None,
    include_archived: bool = False,
    q: str | None = Query(default=None, max_length=100, description="Recherche nom / hôte / FQDN"),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> list[AssetOut]:
    stmt = select(Asset).where(Asset.org_id == org_id)
    if not include_archived:
        stmt = stmt.where(Asset.archived.is_(False))
    if type is not None:
        stmt = stmt.where(Asset.type == type)
    if zone_id is not None:
        stmt = stmt.where(Asset.zone_id == zone_id)
    if internet_exposed is not None:
        stmt = stmt.where(Asset.internet_exposed.is_(internet_exposed))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Asset.name.ilike(pattern), Asset.hostname.ilike(pattern), Asset.fqdn.ilike(pattern))
        )
    return assets_out(db, org_id, db.scalars(stmt.order_by(Asset.name).limit(limit).offset(offset)))


@router.post("", response_model=AssetOut, status_code=status.HTTP_201_CREATED)
def create(body: AssetCreate, request: Request, db: DbSession, user: CartoWriter) -> AssetOut:
    try:
        asset = create_asset(db, body, user, client_ip(request))
    except IntegrityError:
        db.rollback()
        raise conflict(DUPLICATE_NAME) from None
    db.commit()
    return asset_out(db, asset)


@router.post("/import", response_model=ImportReport)
def import_csv(
    request: Request,
    db: DbSession,
    user: CartoWriter,
    file: UploadFile = File(description="CSV UTF-8, séparateur « , » ou « ; »"),
    dry_run: bool = Query(default=False, description="Valider sans enregistrer"),
) -> ImportReport:
    """Import tout-ou-rien : si une ligne est invalide, rien n'est enregistré (422 + rapport)."""
    content = file.file.read(asset_import.MAX_BYTES + 1)
    if len(content) > asset_import.MAX_BYTES:
        raise unprocessable("Fichier trop volumineux (2 Mo maximum)")
    report = asset_import.import_assets(db, content, user, client_ip(request), dry_run=dry_run)
    if report.errors:
        db.rollback()
        raise asset_import.import_failed(report)
    if dry_run:
        db.rollback()
    else:
        db.commit()
    return report


@router.get("/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> AssetOut:
    return asset_out(db, get_in_org(db, Asset, asset_id, org_id))


@router.get("/{asset_id}/confidentiality", response_model=ConfidentialityOut)
def confidentiality(asset_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> Explanation:
    """D'où vient la durée X de l'actif : services, durées, chaîne de dépendances."""
    return explain_asset(db, get_in_org(db, Asset, asset_id, org_id))


@router.patch("/{asset_id}", response_model=AssetOut)
def update(
    asset_id: uuid.UUID, body: AssetUpdate, request: Request, db: DbSession, user: CartoWriter
) -> AssetOut:
    asset = get_in_org(db, Asset, asset_id, user.org_id)
    try:
        if update_asset(db, asset, body, user, client_ip(request)):
            db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict(DUPLICATE_NAME) from None
    return asset_out(db, asset)


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive(asset_id: uuid.UUID, request: Request, db: DbSession, user: CartoWriter) -> Response:
    """Archive l'actif (pas de suppression : l'historique et les preuves restent)."""
    asset = get_in_org(db, Asset, asset_id, user.org_id)
    if update_asset(db, asset, AssetUpdate(archived=True), user, client_ip(request)):
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{asset_id}/history", response_model=list[AssetHistoryOut])
def history(asset_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> list[AssetHistory]:
    asset = get_in_org(db, Asset, asset_id, org_id)
    stmt = (
        select(AssetHistory)
        .where(AssetHistory.asset_id == asset.id, AssetHistory.org_id == org_id)
        .order_by(AssetHistory.created_at, AssetHistory.id)
    )
    return list(db.scalars(stmt))
