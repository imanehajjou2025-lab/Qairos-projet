"""M1 — rôles, matrice de permissions et règles de séparation des tâches."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import func, select

from app.deps import CurrentUser, DbSession, client_ip, get_in_org, require_permission
from app.errors import bad_request, conflict
from app.models import Role, RoleDefinition, RolePermission, SodRule, User, UserRole
from app.permissions import CATALOG
from app.schemas.rbac import (
    MatrixOut,
    PermissionOut,
    RoleCreate,
    RoleOut,
    RolePermissionsUpdate,
    RoleUpdate,
    SodRuleCreate,
    SodRuleOut,
    SodRuleUpdate,
)
from app.services import audit, events, rbac
from app.services.persist import flush_or_conflict

router = APIRouter(prefix="/roles", tags=["rôles et permissions"])
permissions_router = APIRouter(prefix="/permissions", tags=["rôles et permissions"])
sod_router = APIRouter(prefix="/sod-rules", tags=["rôles et permissions"])

RolesAdmin = Depends(require_permission("roles.manage"))


def _permission_out(code: str) -> PermissionOut:
    p = CATALOG[code]
    return PermissionOut(code=p.code, label=p.label, human_only=p.human_only)


def _role_out(db: Any, role: RoleDefinition) -> RoleOut:
    codes = sorted(
        db.scalars(select(RolePermission.permission_code).where(RolePermission.role_id == role.id))
    )
    primary = (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.org_id == role.org_id, User.role == Role(role.code))
        )
        if role.is_system
        else 0
    )
    extra = db.scalar(select(func.count()).select_from(UserRole).where(UserRole.role_id == role.id))
    conflicts = [
        r.code for r in rbac.static_conflicts(set(codes), rbac.active_sod_rules(db, role.org_id))
    ]
    return RoleOut(
        id=role.id,
        code=role.code,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        permissions=codes,
        users_count=(primary or 0) + (extra or 0),
        sod_conflicts=conflicts,
    )


@permissions_router.get("", response_model=list[PermissionOut])
def list_permissions(user: CurrentUser) -> list[PermissionOut]:
    return [_permission_out(c) for c in sorted(CATALOG)]


@router.get("", response_model=list[RoleOut])
def list_roles(db: DbSession, user: CurrentUser) -> list[RoleOut]:
    roles = db.scalars(
        select(RoleDefinition)
        .where(RoleDefinition.org_id == user.org_id)
        .order_by(RoleDefinition.is_system.desc(), RoleDefinition.code)
    )
    return [_role_out(db, r) for r in roles]


@router.get("/matrix", response_model=MatrixOut)
def matrix(db: DbSession, user: CurrentUser) -> MatrixOut:
    """Matrice permission × rôle de l'organisation (pour l'écran de gestion des permissions)."""
    roles = list(
        db.scalars(
            select(RoleDefinition)
            .where(RoleDefinition.org_id == user.org_id)
            .order_by(RoleDefinition.is_system.desc(), RoleDefinition.code)
        )
    )
    code_by_id = {r.id: r.code for r in roles}
    grants: dict[str, list[str]] = {c: [] for c in sorted(CATALOG)}
    for role_id, perm in db.execute(
        select(RolePermission.role_id, RolePermission.permission_code).where(
            RolePermission.org_id == user.org_id
        )
    ):
        if perm in grants and role_id in code_by_id:
            grants[perm].append(code_by_id[role_id])
    return MatrixOut(
        roles=[r.code for r in roles],
        permissions=[_permission_out(c) for c in sorted(CATALOG)],
        grants={c: sorted(v) for c, v in grants.items()},
    )


@router.post("", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def create_role(
    body: RoleCreate, request: Request, db: DbSession, admin: User = RolesAdmin
) -> RoleOut:
    codes = rbac.validate_permission_codes(body.permissions)
    if db.scalar(
        select(RoleDefinition.id).where(
            RoleDefinition.org_id == admin.org_id, RoleDefinition.code == body.code
        )
    ):
        raise conflict("Un rôle porte déjà ce code")
    role = RoleDefinition(
        org_id=admin.org_id,
        code=body.code,
        name=body.name,
        description=body.description,
        is_system=False,
        created_by=admin.id,
    )
    db.add(role)
    flush_or_conflict(db, "Un rôle porte déjà ce code")
    for code in codes:
        db.add(RolePermission(role_id=role.id, org_id=admin.org_id, permission_code=code))
    audit.record(
        db,
        org_id=admin.org_id,
        user_id=admin.id,
        action="role.create",
        entity_type="role",
        entity_id=role.id,
        payload={"code": role.code, "permissions": codes},
        ip=client_ip(request),
    )
    db.commit()
    return _role_out(db, role)


@router.get("/{role_id}", response_model=RoleOut)
def get_role(role_id: uuid.UUID, db: DbSession, user: CurrentUser) -> RoleOut:
    return _role_out(db, get_in_org(db, RoleDefinition, role_id, user.org_id))


@router.patch("/{role_id}", response_model=RoleOut)
def update_role(
    role_id: uuid.UUID,
    body: RoleUpdate,
    request: Request,
    db: DbSession,
    admin: User = RolesAdmin,
) -> RoleOut:
    role = get_in_org(db, RoleDefinition, role_id, admin.org_id)
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(role, field, value)
    if changes:
        audit.record(
            db,
            org_id=admin.org_id,
            user_id=admin.id,
            action="role.update",
            entity_type="role",
            entity_id=role.id,
            payload=changes,
            ip=client_ip(request),
        )
        db.commit()
    return _role_out(db, role)


@router.put("/{role_id}/permissions", response_model=RoleOut)
def set_permissions(
    role_id: uuid.UUID,
    body: RolePermissionsUpdate,
    request: Request,
    db: DbSession,
    admin: User = RolesAdmin,
) -> RoleOut:
    """Remplace les permissions d'un rôle (effet immédiat : elles sont relues à chaque requête)."""
    role = get_in_org(db, RoleDefinition, role_id, admin.org_id)
    codes = rbac.validate_permission_codes(body.permissions)
    rbac.check_role_permissions(role, codes)
    current = set(
        db.scalars(select(RolePermission.permission_code).where(RolePermission.role_id == role.id))
    )
    new = set(codes)
    for code in current - new:
        db.delete(db.get(RolePermission, (role.id, code)))
    for code in new - current:
        db.add(RolePermission(role_id=role.id, org_id=admin.org_id, permission_code=code))
    audit.record(
        db,
        org_id=admin.org_id,
        user_id=admin.id,
        action="role.permissions_changed",
        entity_type="role",
        entity_id=role.id,
        payload={"added": sorted(new - current), "removed": sorted(current - new)},
        ip=client_ip(request),
    )
    events.emit(db, admin.org_id, "access.permissions_changed", "role", role.id)
    db.commit()
    return _role_out(db, role)


@router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_role(
    role_id: uuid.UUID, request: Request, db: DbSession, admin: User = RolesAdmin
) -> Response:
    role = get_in_org(db, RoleDefinition, role_id, admin.org_id)
    if role.is_system:
        raise bad_request("Un rôle système ne peut pas être supprimé")
    if db.scalar(select(func.count()).select_from(UserRole).where(UserRole.role_id == role.id)):
        raise conflict("Ce rôle est encore attribué à des utilisateurs")
    audit.record(
        db,
        org_id=admin.org_id,
        user_id=admin.id,
        action="role.delete",
        entity_type="role",
        entity_id=role.id,
        payload={"code": role.code},
        ip=client_ip(request),
    )
    db.delete(role)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Règles de séparation des tâches -----------------------------------------------


@sod_router.get("", response_model=list[SodRuleOut])
def list_sod_rules(db: DbSession, user: CurrentUser) -> list[SodRule]:
    return list(
        db.scalars(select(SodRule).where(SodRule.org_id == user.org_id).order_by(SodRule.code))
    )


@sod_router.post("", response_model=SodRuleOut, status_code=status.HTTP_201_CREATED)
def create_sod_rule(
    body: SodRuleCreate, request: Request, db: DbSession, admin: User = RolesAdmin
) -> SodRule:
    for action in (body.action_a, body.action_b):
        if action not in CATALOG:
            raise bad_request(f"Permission inconnue : {action}")
    rule = SodRule(org_id=admin.org_id, active=True, **body.model_dump())
    db.add(rule)
    flush_or_conflict(db, "Une règle porte déjà ce code")
    audit.record(
        db,
        org_id=admin.org_id,
        user_id=admin.id,
        action="sod_rule.create",
        entity_type="sod_rule",
        entity_id=rule.id,
        payload={"code": rule.code},
        ip=client_ip(request),
    )
    db.commit()
    return rule


@sod_router.patch("/{rule_id}", response_model=SodRuleOut)
def update_sod_rule(
    rule_id: uuid.UUID,
    body: SodRuleUpdate,
    request: Request,
    db: DbSession,
    admin: User = RolesAdmin,
) -> SodRule:
    rule = get_in_org(db, SodRule, rule_id, admin.org_id)
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(rule, field, value)
    if changes:
        audit.record(
            db,
            org_id=admin.org_id,
            user_id=admin.id,
            action="sod_rule.update",
            entity_type="sod_rule",
            entity_id=rule.id,
            payload={k: str(v) for k, v in changes.items()},
            ip=client_ip(request),
        )
        db.commit()
    return rule
