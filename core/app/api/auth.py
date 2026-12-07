import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from app.config import get_settings
from app.deps import CurrentSession, CurrentUser, DbSession, client_ip, get_in_org
from app.errors import unauthorized
from app.models import Role, SessionKind, User, UserSession
from app.schemas.org import LoginRequest, MeOut, TokenResponse
from app.schemas.rbac import SessionOut
from app.security import verify_password
from app.services import audit, rbac, sessions

router = APIRouter(prefix="/auth", tags=["authentification"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: DbSession) -> TokenResponse:
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    password_ok = verify_password(body.password, user.password_hash if user else None)
    # Un compte de service n'ouvre jamais de session par mot de passe (jeton dédié).
    refused = user is None or not password_ok or not user.is_active or user.role == Role.AI_SERVICE

    if refused:
        if user is not None:
            reason = "bad_password" if not password_ok else "inactive"
            if user.role == Role.AI_SERVICE:
                reason = "service_account"
            audit.record(
                db,
                org_id=user.org_id,
                user_id=user.id,
                action="auth.login_failed",
                entity_type="user",
                entity_id=user.id,
                payload={"reason": reason},
                ip=client_ip(request),
            )
            db.commit()
        # Message unique : on ne révèle pas si le compte existe.
        raise unauthorized("Identifiants invalides")

    assert user is not None  # noqa: S101 - garanti par `refused`
    ttl = get_settings().jwt_expires_minutes * 60
    session, token = sessions.open_session(
        db,
        user,
        kind=SessionKind.LOGIN,
        ttl_seconds=ttl,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    user.last_login_at = sessions.now()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        payload={"session_id": str(session.id)},
        ip=client_ip(request),
    )
    db.commit()
    return TokenResponse(access_token=token, expires_in=ttl)


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser, db: DbSession) -> MeOut:
    out = MeOut.model_validate(user)
    out.permissions = sorted(rbac.effective_permissions(db, user))
    return out


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(session: CurrentSession, user: CurrentUser, request: Request, db: DbSession) -> Response:
    sessions.revoke(session, user.id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="auth.logout",
        entity_type="session",
        entity_id=session.id,
        ip=client_ip(request),
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sessions", response_model=list[SessionOut])
def my_sessions(user: CurrentUser, session: CurrentSession, db: DbSession) -> list[SessionOut]:
    out = []
    for s in sessions.active_sessions(db, user.id, user.org_id):
        item = SessionOut.model_validate(s)
        item.current = s.id == session.id
        out.append(item)
    return out


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_my_session(
    session_id: uuid.UUID, user: CurrentUser, request: Request, db: DbSession
) -> Response:
    target = get_in_org(db, UserSession, session_id, user.org_id)
    if target.user_id != user.id:
        from app.errors import not_found

        raise not_found()
    sessions.revoke(target, user.id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="auth.session_revoked",
        entity_type="session",
        entity_id=target.id,
        ip=client_ip(request),
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
