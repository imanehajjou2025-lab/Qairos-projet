import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import DbSession, client_ip, get_in_org, require_roles
from app.errors import bad_request, conflict
from app.models import Role, User
from app.schemas.org import UserCreate, UserOut, UserUpdate
from app.security import hash_password
from app.services import audit

router = APIRouter(prefix="/users", tags=["utilisateurs"])

AdminUser = Depends(require_roles(Role.ADMIN))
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
        password_hash=hash_password(body.password),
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
