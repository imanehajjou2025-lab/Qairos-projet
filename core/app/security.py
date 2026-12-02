"""Mots de passe (Argon2id) et jetons d'accès JWT."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

_hasher = PasswordHasher()
# Empreinte factice : vérifiée quand l'email est inconnu, pour un temps de réponse constant.
_DUMMY_HASH = _hasher.hash("qairos-dummy-password")

PASSWORD_MIN_LENGTH = 12


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    org_id: uuid.UUID


class InvalidTokenError(Exception):
    pass


def create_access_token(user_id: uuid.UUID, org_id: uuid.UUID, role: str) -> tuple[str, int]:
    """Renvoie (jeton, durée de validité en secondes)."""
    settings = get_settings()
    now = datetime.now(UTC)
    expires_in = settings.jwt_expires_minutes * 60
    payload = {
        "sub": str(user_id),
        "org": str(org_id),
        "role": role,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
        "iss": "qairos-core",
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(token: str) -> TokenClaims:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer="qairos-core",
            options={"require": ["sub", "org", "exp", "iat", "type"]},
        )
        if payload["type"] != "access":
            raise InvalidTokenError
        return TokenClaims(user_id=uuid.UUID(payload["sub"]), org_id=uuid.UUID(payload["org"]))
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise InvalidTokenError from exc
