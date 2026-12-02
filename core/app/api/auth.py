from fastapi import APIRouter, Request
from sqlalchemy import select

from app.deps import CurrentUser, DbSession, client_ip
from app.errors import unauthorized
from app.models import User
from app.schemas.org import LoginRequest, MeOut, TokenResponse
from app.security import create_access_token, verify_password
from app.services import audit

router = APIRouter(prefix="/auth", tags=["authentification"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: DbSession) -> TokenResponse:
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    password_ok = verify_password(body.password, user.password_hash if user else None)

    if user is None or not password_ok or not user.is_active:
        if user is not None:
            reason = "bad_password" if not password_ok else "inactive"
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

    token, expires_in = create_access_token(user.id, user.org_id, user.role.value)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        ip=client_ip(request),
    )
    db.commit()
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser) -> User:
    return user
