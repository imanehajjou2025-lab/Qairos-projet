"""Dépendances FastAPI : utilisateur courant, organisation courante, rôles, accès par org."""

import ipaddress
import uuid
from collections.abc import Callable
from typing import Annotated, TypeVar

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import forbidden, not_found, unauthorized
from app.models import Role, User
from app.models.base import OrgScopedMixin
from app.security import InvalidTokenError, decode_access_token

_bearer = HTTPBearer(auto_error=False, description="Jeton obtenu via POST /api/v1/auth/login")

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise unauthorized("Jeton invalide ou expiré") from None
    user = db.get(User, claims.user_id)
    # Le rôle et l'état sont relus en base : un changement s'applique immédiatement.
    if user is None or not user.is_active or user.org_id != claims.org_id:
        raise unauthorized("Jeton invalide ou expiré")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_org(user: CurrentUser) -> uuid.UUID:
    """org_id de l'utilisateur : seule source du périmètre de données d'une requête."""
    return user.org_id


CurrentOrg = Annotated[uuid.UUID, Depends(get_current_org)]


def require_roles(*roles: Role) -> Callable[[User], User]:
    allowed = frozenset(roles)

    def _check(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise forbidden()
        return user

    return _check


# Matrice des rôles (section 9 du brief initial).
CARTO_WRITERS = (Role.ADMIN, Role.RSSI, Role.ANALYST)  # actifs, services, cartographie
CartoWriter = Annotated[User, Depends(require_roles(*CARTO_WRITERS))]
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]  # utilisateurs, périmètres
Collector = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RSSI, Role.ANALYST))]  # scans
ObservationReviewer = Annotated[User, Depends(require_roles(Role.RSSI, Role.ANALYST))]


def client_ip(request: Request) -> str | None:
    """Adresse du client si c'est une IP valide (sinon None, la colonne est de type INET)."""
    if request.client is None:
        return None
    try:
        return str(ipaddress.ip_address(request.client.host))
    except ValueError:
        return None


M = TypeVar("M", bound=OrgScopedMixin)


def get_in_org(db: Session, model: type[M], obj_id: uuid.UUID, org_id: uuid.UUID) -> M:
    """Charge un objet de l'organisation ; 404 s'il n'existe pas ou appartient à une autre."""
    obj = db.get(model, obj_id)
    if obj is None or obj.org_id != org_id:
        raise not_found()
    return obj
