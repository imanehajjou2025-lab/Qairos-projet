"""RBAC en données : permissions effectives, validation des rôles, conflits SoD."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.errors import bad_request
from app.models import Role, RoleDefinition, RolePermission, SodRule, SodScope, User, UserRole
from app.permissions import CATALOG, HUMAN_ONLY, LOCKOUT_GUARD


def _role_ids_subquery(user: User):  # type: ignore[no-untyped-def]
    return select(RoleDefinition.id).where(
        RoleDefinition.org_id == user.org_id,
        or_(
            RoleDefinition.code == user.role.value,
            RoleDefinition.id.in_(select(UserRole.role_id).where(UserRole.user_id == user.id)),
        ),
    )


def effective_permissions(db: Session, user: User) -> frozenset[str]:
    """Permissions du rôle principal + des rôles additionnels (lues en base à chaque appel)."""
    codes = set(
        db.scalars(
            select(RolePermission.permission_code).where(
                RolePermission.org_id == user.org_id,
                RolePermission.role_id.in_(_role_ids_subquery(user)),
            )
        )
    )
    if user.role == Role.AI_SERVICE:
        # Défense en profondeur : un compte de service n'a jamais de droit de décision.
        codes -= HUMAN_ONLY
    return frozenset(codes)


def primary_role_permissions(db: Session, user: User) -> frozenset[str]:
    return frozenset(
        db.scalars(
            select(RolePermission.permission_code)
            .join(RoleDefinition, RoleDefinition.id == RolePermission.role_id)
            .where(RoleDefinition.org_id == user.org_id, RoleDefinition.code == user.role.value)
        )
    )


def permission_origins(db: Session, user: User) -> dict[str, list[str]]:
    """Pour chaque permission effective : les rôles qui l'accordent."""
    rows = db.execute(
        select(RolePermission.permission_code, RoleDefinition.code)
        .join(RoleDefinition, RoleDefinition.id == RolePermission.role_id)
        .where(
            RolePermission.org_id == user.org_id,
            RolePermission.role_id.in_(_role_ids_subquery(user)),
        )
    )
    origins: dict[str, list[str]] = {}
    for code, role in rows:
        origins.setdefault(code, []).append(role)
    if user.role == Role.AI_SERVICE:
        origins = {c: r for c, r in origins.items() if c not in HUMAN_ONLY}
    return {c: sorted(r) for c, r in sorted(origins.items())}


def additional_roles(db: Session, user_id: uuid.UUID, org_id: uuid.UUID) -> list[RoleDefinition]:
    return list(
        db.scalars(
            select(RoleDefinition)
            .join(UserRole, UserRole.role_id == RoleDefinition.id)
            .where(UserRole.user_id == user_id, RoleDefinition.org_id == org_id)
            .order_by(RoleDefinition.code)
        )
    )


def validate_permission_codes(codes: list[str]) -> list[str]:
    unknown = sorted({c for c in codes if c not in CATALOG})
    if unknown:
        raise bad_request(f"Permission(s) inconnue(s) : {', '.join(unknown)}")
    return sorted(set(codes))


def check_role_permissions(role: RoleDefinition, codes: list[str]) -> None:
    """Règles qui ne dépendent pas de l'administrateur qui modifie la matrice."""
    if role.code == Role.AI_SERVICE.value:
        forbidden = sorted(set(codes) & HUMAN_ONLY)
        if forbidden:
            raise bad_request(
                "Le service IA ne peut pas recevoir de droit de décision : " + ", ".join(forbidden)
            )
    if role.is_system:
        required = LOCKOUT_GUARD.get(Role(role.code), frozenset())
        missing = sorted(required - set(codes))
        if missing:
            raise bad_request(
                "Retrait refusé : l'organisation ne serait plus administrable "
                f"({', '.join(missing)})"
            )


def active_sod_rules(
    db: Session, org_id: uuid.UUID, scope: SodScope | None = None
) -> list[SodRule]:
    stmt = select(SodRule).where(SodRule.org_id == org_id, SodRule.active.is_(True))
    if scope is not None:
        stmt = stmt.where(SodRule.scope == scope)
    return list(db.scalars(stmt.order_by(SodRule.code)))


def static_conflicts(permissions: frozenset[str] | set[str], rules: list[SodRule]) -> list[SodRule]:
    return [
        r
        for r in rules
        if r.scope == SodScope.STATIC and r.action_a in permissions and r.action_b in permissions
    ]
