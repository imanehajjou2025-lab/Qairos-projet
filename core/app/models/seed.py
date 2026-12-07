"""Amorçage d'une organisation : rôles système, matrice de permissions, règles SoD.

Branché sur l'insertion d'une `Organization` : quel que soit le chemin de création (commande
d'amorçage, tests, futur import), une organisation possède toujours ses rôles système.
Idempotent : ne recrée jamais ce qui existe déjà (la matrice modifiée par un administrateur
n'est donc jamais réinitialisée).
"""

import uuid

from sqlalchemy import event, insert, select
from sqlalchemy.engine import Connection

from app.models.org import Organization
from app.models.rbac import RoleDefinition, RolePermission, SodRule
from app.permissions import (
    DEFAULT_ROLE_PERMISSIONS,
    DEFAULT_SOD_RULES,
    SYSTEM_ROLE_LABELS,
)

_roles = RoleDefinition.__table__
_role_permissions = RolePermission.__table__
_sod_rules = SodRule.__table__


def seed_organization(conn: Connection, org_id: uuid.UUID) -> None:
    existing_roles = set(conn.scalars(select(_roles.c.code).where(_roles.c.org_id == org_id)))
    for role, (name, description) in SYSTEM_ROLE_LABELS.items():
        if role.value in existing_roles:
            continue
        role_id = uuid.uuid4()
        conn.execute(
            insert(_roles).values(
                id=role_id,
                org_id=org_id,
                code=role.value,
                name=name,
                description=description,
                is_system=True,
            )
        )
        permissions = sorted(DEFAULT_ROLE_PERMISSIONS[role])
        if permissions:
            conn.execute(
                insert(_role_permissions),
                [
                    {"role_id": role_id, "org_id": org_id, "permission_code": code}
                    for code in permissions
                ],
            )

    existing_rules = set(
        conn.scalars(select(_sod_rules.c.code).where(_sod_rules.c.org_id == org_id))
    )
    for rule in DEFAULT_SOD_RULES:
        if rule["code"] not in existing_rules:
            conn.execute(
                insert(_sod_rules).values(id=uuid.uuid4(), org_id=org_id, active=True, **rule)
            )


@event.listens_for(Organization, "after_insert")
def _seed_new_organization(_mapper: object, connection: Connection, target: Organization) -> None:
    seed_organization(connection, target.id)
