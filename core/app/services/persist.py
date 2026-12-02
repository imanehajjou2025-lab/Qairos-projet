"""Aides d'écriture : violation d'unicité → 409 au lieu d'une erreur 500."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import conflict


def flush_or_conflict(db: Session, message: str) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict(message) from None
