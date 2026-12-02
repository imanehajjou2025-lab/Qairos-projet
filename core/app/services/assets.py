"""Logique métier des actifs, partagée par l'API et l'import CSV."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.deps import get_in_org
from app.models import Asset, AssetHistory, User, Zone
from app.schemas.assets import AssetCreate, AssetUpdate
from app.services import audit
from app.services.changes import apply_changes, snapshot

DUPLICATE_NAME = "Un actif porte déjà ce nom"


def check_zone(db: Session, zone_id: uuid.UUID | None, org_id: uuid.UUID) -> None:
    """Une zone référencée doit appartenir à l'organisation (sinon 404)."""
    if zone_id is not None:
        get_in_org(db, Zone, zone_id, org_id)


def _history(db: Session, asset: Asset, user: User, diff: dict[str, Any]) -> None:
    db.add(AssetHistory(org_id=asset.org_id, asset_id=asset.id, changed_by=user.id, diff=diff))


def create_asset(db: Session, body: AssetCreate, user: User, ip: str | None) -> Asset:
    check_zone(db, body.zone_id, user.org_id)
    asset = Asset(org_id=user.org_id, **body.model_dump())
    db.add(asset)
    db.flush()
    _history(db, asset, user, {"created": snapshot(asset)})
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="asset.create",
        entity_type="asset",
        entity_id=asset.id,
        payload={"name": asset.name},
        ip=ip,
    )
    return asset


def update_asset(
    db: Session, asset: Asset, body: AssetUpdate, user: User, ip: str | None
) -> dict[str, Any]:
    if "zone_id" in body.model_fields_set:
        check_zone(db, body.zone_id, user.org_id)
    diff = apply_changes(asset, body)
    if diff:
        db.flush()
        _history(db, asset, user, diff)
        action = "asset.update"
        if set(diff) == {"archived"}:
            action = "asset.archive" if asset.archived else "asset.restore"
        audit.record(
            db,
            org_id=user.org_id,
            user_id=user.id,
            action=action,
            entity_type="asset",
            entity_id=asset.id,
            payload=diff,
            ip=ip,
        )
    return diff
