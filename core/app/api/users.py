import secrets
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.deps import DbSession, client_ip, get_in_org, require_permission
from app.errors import bad_request, conflict, forbidden
from app.models import AuditLog, Role, RoleDefinition, SessionKind, SodScope, User, UserRole
from app.schemas.org import AuditLogOut, UserCreate, UserOut, UserUpdate
from app.schemas.rbac import (
    ServiceTokenOut,
    ServiceTokenRequest,
    UserPermissionsOut,
    UserRolesUpdate,
)
from app.security import hash_password
from app.services import audit, events, rbac, sessions, studies

router = APIRouter(prefix="/users", tags=["utilisateurs"])

AdminUser = Depends(require_permission("users.manage"))
EMAIL_TAKEN = "Un compte existe déjà avec cet email"


@router.get("", response_model=list[UserOut])
def list_users(db: DbSession, admin: User = AdminUser) -> list[User]:
    stmt = select(User).where(User.org_id == admin.org_id).order_by(User.email)
    return list(db.scalars(stmt))


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, request: Request, db: DbSession, admin: User = AdminUser) -> User:
    if db.scalar(select(User.id).where(User.email == body.email)) is not None:
        raise conflict(EMAIL_TAKEN)
    user = User(
        org_id=admin.org_id,
        email=body.email,
        full_name=body.full_name,
        role=body.role,
        password_hash=hash_password(body.password or secrets.token_urlsafe(48)),
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict(EMAIL_TAKEN) from None
    audit.record(
        db,
        org_id=admin.org_id,
        user_id=admin.id,
        action="user.create",
        entity_type="user",
        entity_id=user.id,
        payload={"email": user.email, "role": user.role.value},
        ip=client_ip(request),
    )
    db.commit()
    return user


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, db: DbSession, admin: User = AdminUser) -> User:
    return get_in_org(db, User, user_id, admin.org_id)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    request: Request,
    db: DbSession,
    admin: User = AdminUser,
) -> User:
    user = get_in_org(db, User, user_id, admin.org_id)
    if studies.is_member_account(db, user.id) and set(body.model_fields_set) - {"is_active"}:
        raise forbidden("Compte consultant du dossier : seule son activation peut être modifiée")
    if body.role is not None and (body.role == Role.AI_SERVICE) != (user.role == Role.AI_SERVICE):
        raise bad_request(
            "Un compte de service ne peut pas devenir un compte utilisateur (ni l'inverse)"
        )
    if user.id == admin.id and (
        body.is_active is False or (body.role is not None and body.role != Role.ADMIN)
    ):
        raise bad_request("Un administrateur ne peut ni se désactiver ni retirer son propre rôle")

    changes: dict[str, Any] = {}
    if body.full_name is not None and body.full_name != user.full_name:
        changes["full_name"] = {"before": user.full_name, "after": body.full_name}
        user.full_name = body.full_name
    if body.role is not None and body.role != user.role:
        changes["role"] = {"before": user.role.value, "after": body.role.value}
        user.role = body.role
    if body.is_active is not None and body.is_active != user.is_active:
        changes["is_active"] = {"before": user.is_active, "after": body.is_active}
        user.is_active = body.is_active
    if body.password is not None:
        changes["password"] = "modifié"  # noqa: S105 - jamais la valeur
        user.password_hash = hash_password(body.password)

    if changes:
        # Mot de passe changé ou compte suspendu : les sessions ouvertes sont coupées.
        if "password" in changes or changes.get("is_active", {}).get("after") is False:
            sessions.revoke_all(db, user.id, admin.org_id, admin.id)
        if "role" in changes:
            events.emit(db, admin.org_id, "access.role_changed", "user", user.id, changes["role"])
        audit.record(
            db,
            org_id=admin.org_id,
            user_id=admin.id,
            action="user.update",
            entity_type="user",
            entity_id=user.id,
            payload=changes,
            ip=client_ip(request),
        )
        db.commit()
    return user


@router.put("/{user_id}/roles", response_model=UserPermissionsOut)
def set_additional_roles(
    user_id: uuid.UUID,
    body: UserRolesUpdate,
    request: Request,
    db: DbSession,
    admin: User = AdminUser,
) -> UserPermissionsOut:
    """Remplace les rôles additionnels (en plus du rôle principal)."""
    user = get_in_org(db, User, user_id, admin.org_id)
    if user.role == Role.AI_SERVICE and body.role_ids:
        raise bad_request("Un compte de service n'a pas de rôle additionnel")
    wanted = {
        r.id: r
        for r in (get_in_org(db, RoleDefinition, rid, admin.org_id) for rid in body.role_ids)
    }
    wanted = {rid: r for rid, r in wanted.items() if r.code != user.role.value}
    current = set(db.scalars(select(UserRole.role_id).where(UserRole.user_id == user.id)))
    for rid in current - wanted.keys():
        db.delete(db.get(UserRole, (user.id, rid)))
    for rid in wanted.keys() - current:
        db.add(UserRole(user_id=user.id, role_id=rid, org_id=admin.org_id, assigned_by=admin.id))
    audit.record(
        db,
        org_id=admin.org_id,
        user_id=admin.id,
        action="user.roles_changed",
        entity_type="user",
        entity_id=user.id,
        payload={"roles": sorted(r.code for r in wanted.values())},
        ip=client_ip(request),
    )
    events.emit(db, admin.org_id, "access.role_changed", "user", user.id)
    db.commit()
    return _permissions_out(db, user)


def _permissions_out(db: DbSession, user: User) -> UserPermissionsOut:
    effective = rbac.effective_permissions(db, user)
    rules = rbac.active_sod_rules(db, user.org_id, SodScope.STATIC)
    return UserPermissionsOut(
        primary_role=user.role.value,
        additional_roles=[r.code for r in rbac.additional_roles(db, user.id, user.org_id)],
        permissions=rbac.permission_origins(db, user),
        sod_conflicts=[r.code for r in rbac.static_conflicts(effective, rules)],
    )


@router.get("/{user_id}/permissions", response_model=UserPermissionsOut)
def user_permissions(
    user_id: uuid.UUID, db: DbSession, admin: User = AdminUser
) -> UserPermissionsOut:
    return _permissions_out(db, get_in_org(db, User, user_id, admin.org_id))


@router.get("/{user_id}/activity", response_model=list[AuditLogOut])
def user_activity(
    user_id: uuid.UUID, db: DbSession, admin: User = AdminUser, limit: int = 100
) -> list[AuditLog]:
    """Actions faites par l'utilisateur et actions faites sur son compte."""
    user = get_in_org(db, User, user_id, admin.org_id)
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.org_id == admin.org_id,
            (AuditLog.user_id == user.id)
            | ((AuditLog.entity_type == "user") & (AuditLog.entity_id == user.id)),
        )
        .order_by(AuditLog.created_at.desc())
        .limit(min(max(limit, 1), 500))
    )
    return list(db.scalars(stmt))


@router.post("/{user_id}/revoke-sessions")
def revoke_user_sessions(
    user_id: uuid.UUID, request: Request, db: DbSession, admin: User = AdminUser
) -> dict[str, int]:
    user = get_in_org(db, User, user_id, admin.org_id)
    count = sessions.revoke_all(db, user.id, admin.org_id, admin.id)
    audit.record(
        db,
        org_id=admin.org_id,
        user_id=admin.id,
        action="user.sessions_revoked",
        entity_type="user",
        entity_id=user.id,
        payload={"count": count},
        ip=client_ip(request),
    )
    db.commit()
    return {"revoked": count}


@router.post("/{user_id}/service-token", response_model=ServiceTokenOut)
def issue_service_token(
    user_id: uuid.UUID,
    body: ServiceTokenRequest,
    request: Request,
    db: DbSession,
    admin: User = AdminUser,
) -> ServiceTokenOut:
    """Jeton à durée limitée d'un compte de service (affiché une seule fois, révocable)."""
    account = get_in_org(db, User, user_id, admin.org_id)
    if account.role != Role.AI_SERVICE or not account.is_active:
        raise bad_request("Ce compte n'est pas un compte de service actif")
    session, token = sessions.open_session(
        db,
        account,
        kind=SessionKind.SERVICE,
        ttl_seconds=body.days * 86400,
        ip=client_ip(request),
        user_agent="service-token",
    )
    audit.record(
        db,
        org_id=admin.org_id,
        user_id=admin.id,
        action="user.service_token_issued",
        entity_type="user",
        entity_id=account.id,
        payload={"session_id": str(session.id), "days": body.days},
        ip=client_ip(request),
    )
    db.commit()
    assert get_settings()  # noqa: S101 - configuration chargée
    return ServiceTokenOut(access_token=token, expires_at=session.expires_at, session_id=session.id)
