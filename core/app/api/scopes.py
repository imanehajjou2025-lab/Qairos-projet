import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from app.deps import CurrentOrg, DbSession, ScopeManager, client_ip, get_in_org
from app.errors import unprocessable
from app.models import Scope
from app.schemas.collect import ScopeCheck, ScopeCheckOut, ScopeCreate, ScopeOut, ScopeUpdate
from app.services import audit
from app.services.changes import apply_changes, snapshot
from app.services.persist import flush_or_conflict
from app.services.scope import check_target, normalize_host

router = APIRouter(prefix="/scopes", tags=["collecte"])
DUPLICATE = "Un périmètre porte déjà ce nom"


@router.get("", response_model=list[ScopeOut])
def list_scopes(db: DbSession, org_id: CurrentOrg) -> list[Scope]:
    return list(db.scalars(select(Scope).where(Scope.org_id == org_id).order_by(Scope.name)))


@router.post("", response_model=ScopeOut, status_code=status.HTTP_201_CREATED)
def create_scope(body: ScopeCreate, request: Request, db: DbSession, user: ScopeManager) -> Scope:
    scope = Scope(org_id=user.org_id, **body.model_dump())
    db.add(scope)
    flush_or_conflict(db, DUPLICATE)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="scope.create",
        entity_type="scope",
        entity_id=scope.id,
        payload=snapshot(scope),
        ip=client_ip(request),
    )
    db.commit()
    return scope


@router.get("/{scope_id}", response_model=ScopeOut)
def get_scope(scope_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> Scope:
    return get_in_org(db, Scope, scope_id, org_id)


@router.patch("/{scope_id}", response_model=ScopeOut)
def update_scope(
    scope_id: uuid.UUID, body: ScopeUpdate, request: Request, db: DbSession, user: ScopeManager
) -> Scope:
    scope = get_in_org(db, Scope, scope_id, user.org_id)
    diff = apply_changes(scope, body)
    if diff:
        flush_or_conflict(db, DUPLICATE)
        audit.record(
            db,
            org_id=user.org_id,
            user_id=user.id,
            action="scope.update",
            entity_type="scope",
            entity_id=scope.id,
            payload=diff,
            ip=client_ip(request),
        )
        db.commit()
    return scope


@router.delete("/{scope_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scope(
    scope_id: uuid.UUID, request: Request, db: DbSession, user: ScopeManager
) -> Response:
    """Supprime le périmètre ; les observations collectées restent (provenance conservée)."""
    scope = get_in_org(db, Scope, scope_id, user.org_id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="scope.delete",
        entity_type="scope",
        entity_id=scope.id,
        payload=snapshot(scope),
        ip=client_ip(request),
    )
    db.delete(scope)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{scope_id}/check", response_model=ScopeCheckOut)
def check(
    scope_id: uuid.UUID, body: ScopeCheck, db: DbSession, org_id: CurrentOrg
) -> ScopeCheckOut:
    """Une cible appartient-elle au périmètre ? (utilisé par les connecteurs avant un scan)"""
    scope = get_in_org(db, Scope, scope_id, org_id)
    try:
        host = normalize_host(body.target)
    except ValueError as exc:
        raise unprocessable(str(exc)) from None
    decision = check_target(scope.targets, scope.exclusions, host)
    allowed = decision.allowed and scope.active
    reason = decision.reason if scope.active else "périmètre inactif"
    return ScopeCheckOut(target=host, allowed=allowed, reason=reason)
