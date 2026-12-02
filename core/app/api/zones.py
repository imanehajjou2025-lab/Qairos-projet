import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from app.deps import CartoWriter, CurrentOrg, DbSession, client_ip, get_in_org
from app.models import Zone
from app.schemas.assets import ZoneCreate, ZoneOut, ZoneUpdate
from app.services import audit
from app.services.changes import apply_changes, snapshot
from app.services.persist import flush_or_conflict

router = APIRouter(prefix="/zones", tags=["cartographie"])
DUPLICATE = "Une zone porte déjà ce nom"


@router.get("", response_model=list[ZoneOut])
def list_zones(db: DbSession, org_id: CurrentOrg) -> list[Zone]:
    return list(db.scalars(select(Zone).where(Zone.org_id == org_id).order_by(Zone.name)))


@router.post("", response_model=ZoneOut, status_code=status.HTTP_201_CREATED)
def create_zone(body: ZoneCreate, request: Request, db: DbSession, user: CartoWriter) -> Zone:
    zone = Zone(org_id=user.org_id, **body.model_dump())
    db.add(zone)
    flush_or_conflict(db, DUPLICATE)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="zone.create",
        entity_type="zone",
        entity_id=zone.id,
        payload=snapshot(zone),
        ip=client_ip(request),
    )
    db.commit()
    return zone


@router.get("/{zone_id}", response_model=ZoneOut)
def get_zone(zone_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> Zone:
    return get_in_org(db, Zone, zone_id, org_id)


@router.patch("/{zone_id}", response_model=ZoneOut)
def update_zone(
    zone_id: uuid.UUID, body: ZoneUpdate, request: Request, db: DbSession, user: CartoWriter
) -> Zone:
    zone = get_in_org(db, Zone, zone_id, user.org_id)
    diff = apply_changes(zone, body)
    if diff:
        flush_or_conflict(db, DUPLICATE)
        audit.record(
            db,
            org_id=user.org_id,
            user_id=user.id,
            action="zone.update",
            entity_type="zone",
            entity_id=zone.id,
            payload=diff,
            ip=client_ip(request),
        )
        db.commit()
    return zone


@router.delete("/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(zone_id: uuid.UUID, request: Request, db: DbSession, user: CartoWriter) -> Response:
    """Supprime la zone ; ses actifs restent, sans zone."""
    zone = get_in_org(db, Zone, zone_id, user.org_id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="zone.delete",
        entity_type="zone",
        entity_id=zone.id,
        payload=snapshot(zone),
        ip=client_ip(request),
    )
    db.delete(zone)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
