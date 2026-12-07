"""Événements de domaine (« outbox ») : écrits dans la transaction du changement, traités ensuite.

Les modules s'abonnent avec `@on("kind")` ; un événement sans abonné est simplement clos.
Un abonné qui échoue n'annule ni le changement d'origine ni les autres événements : l'erreur est
conservée et l'événement retenté jusqu'à MAX_ATTEMPTS (ensuite : à examiner manuellement).
"""

import logging
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import DomainEvent
from app.services.sessions import now

log = logging.getLogger(__name__)

Handler = Callable[[Session, DomainEvent], None]
_handlers: dict[str, list[Handler]] = {}
MAX_ATTEMPTS = 5


def on(kind: str) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        _handlers.setdefault(kind, []).append(fn)
        return fn

    return register


def emit(
    db: Session,
    org_id: uuid.UUID,
    kind: str,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    payload: dict[str, Any] | None = None,
) -> DomainEvent:
    event = DomainEvent(
        org_id=org_id,
        kind=kind,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=payload or {},
    )
    db.add(event)
    return event


def process_pending(
    db: Session, org_id: uuid.UUID | None = None, limit: int = 200
) -> dict[str, int]:
    """Traite les événements en attente (toutes organisations si `org_id` est None : usage
    système ; chaque abonné ne doit utiliser que `event.org_id`)."""
    stmt = (
        select(DomainEvent)
        .where(DomainEvent.processed_at.is_(None), DomainEvent.attempts < MAX_ATTEMPTS)
        .order_by(DomainEvent.created_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    if org_id is not None:
        stmt = stmt.where(DomainEvent.org_id == org_id)
    done = failed = 0
    for event in list(db.scalars(stmt)):
        try:
            with db.begin_nested():
                for handler in _handlers.get(event.kind, []):
                    handler(db, event)
            event.processed_at = now()
            event.error = None
            done += 1
        except Exception as exc:  # noqa: BLE001 - un abonné défaillant ne bloque pas les autres
            log.exception("Échec du traitement de l'événement %s", event.id)
            event.attempts += 1
            event.error = f"{type(exc).__name__}: {exc}"[:1000]
            failed += 1
    db.commit()
    return {"processed": done, "failed": failed}


def stats(db: Session, org_id: uuid.UUID) -> dict[str, int]:
    base = select(func.count()).select_from(DomainEvent).where(DomainEvent.org_id == org_id)
    return {
        "pending": db.scalar(
            base.where(DomainEvent.processed_at.is_(None), DomainEvent.attempts < MAX_ATTEMPTS)
        )
        or 0,
        "failed": db.scalar(
            base.where(DomainEvent.processed_at.is_(None), DomainEvent.attempts >= MAX_ATTEMPTS)
        )
        or 0,
        "processed": db.scalar(base.where(DomainEvent.processed_at.is_not(None))) or 0,
    }
