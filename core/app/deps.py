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
from app.models import User, UserSession
from app.models.base import OrgScopedMixin
from app.permissions import CATALOG
from app.security import InvalidTokenError, decode_access_token
from app.services import rbac, sessions

_bearer = HTTPBearer(auto_error=False, description="Jeton obtenu via POST /api/v1/auth/login")

DbSession = Annotated[Session, Depends(get_db)]


def get_session(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> UserSession:
    """Session du jeton : doit exister, appartenir à l'utilisateur et à l'organisation du jeton,
    ne pas être révoquée ni expirée. Le rôle et l'état sont relus en base (effet immédiat)."""
    if credentials is None:
        raise unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise unauthorized("Jeton invalide ou expiré") from None
    session = db.get(UserSession, claims.session_id)
    user = db.get(User, claims.user_id)
    if (
        not sessions.is_usable(session, claims.user_id, claims.org_id)
        or user is None
        or not user.is_active
        or user.org_id != claims.org_id
    ):
        raise unauthorized("Jeton invalide ou expiré")
    assert session is not None  # noqa: S101 - garanti par is_usable
    return session


CurrentSession = Annotated[UserSession, Depends(get_session)]


def get_current_user(db: DbSession, session: CurrentSession) -> User:
    user = db.get(User, session.user_id)
    assert user is not None  # noqa: S101 - vérifié dans get_session
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_org(user: CurrentUser) -> uuid.UUID:
    """org_id de l'utilisateur : seule source du périmètre de données d'une requête."""
    return user.org_id


CurrentOrg = Annotated[uuid.UUID, Depends(get_current_org)]


def require_permission(code: str) -> Callable[..., User]:
    """Autorise si l'une des permissions effectives de l'utilisateur est `code` (en base)."""
    if code not in CATALOG:
        raise ValueError(f"Permission inconnue : {code}")

    def _check(db: DbSession, user: CurrentUser) -> User:
        if code not in rbac.effective_permissions(db, user):
            raise forbidden()
        return user

    return _check


# Alias des routes existantes : la matrice par défaut reproduit exactement les anciens rôles.
CartoWriter = Annotated[User, Depends(require_permission("inventory.write"))]
ScopeManager = Annotated[User, Depends(require_permission("scopes.manage"))]
Collector = Annotated[User, Depends(require_permission("collection.run"))]
ObservationReviewer = Annotated[User, Depends(require_permission("observations.review"))]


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
