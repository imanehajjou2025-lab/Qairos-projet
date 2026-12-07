"""Sessions révocables : l'identifiant de session est le `jti` du jeton."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import SessionKind, User, UserSession
from app.security import create_access_token


def now() -> datetime:
    return datetime.now(UTC)


def open_session(
    db: Session,
    user: User,
    *,
    kind: SessionKind,
    ttl_seconds: int,
    ip: str | None,
    user_agent: str | None,
) -> tuple[UserSession, str]:
    """Crée la session et renvoie (session, jeton signé)."""
    session = UserSession(
        id=uuid.uuid4(),
        org_id=user.org_id,
        user_id=user.id,
        kind=kind,
        issued_at=now(),
        expires_at=now() + timedelta(seconds=ttl_seconds),
        ip=ip,
        user_agent=(user_agent or "")[:300] or None,
    )
    db.add(session)
    db.flush()
    token, _ = create_access_token(
        user.id, user.org_id, user.role.value, session_id=session.id, expires_in=ttl_seconds
    )
    return session, token


def is_usable(session: UserSession | None, user_id: uuid.UUID, org_id: uuid.UUID) -> bool:
    return (
        session is not None
        and session.user_id == user_id
        and session.org_id == org_id
        and session.revoked_at is None
        and session.expires_at > now()
    )


def revoke(session: UserSession, by: uuid.UUID | None) -> None:
    if session.revoked_at is None:
        session.revoked_at = now()
        session.revoked_by = by


def revoke_all(
    db: Session,
    user_id: uuid.UUID,
    org_id: uuid.UUID,
    by: uuid.UUID | None,
    *,
    except_id: uuid.UUID | None = None,
) -> int:
    stmt = (
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.org_id == org_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now(), revoked_by=by)
    )
    if except_id is not None:
        stmt = stmt.where(UserSession.id != except_id)
    return db.execute(stmt).rowcount or 0


def active_sessions(db: Session, user_id: uuid.UUID, org_id: uuid.UUID) -> list[UserSession]:
    stmt = (
        select(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.org_id == org_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now(),
        )
        .order_by(UserSession.issued_at.desc())
    )
    return list(db.scalars(stmt))
