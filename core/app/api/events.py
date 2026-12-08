"""Journal d'événements métier (outbox) : suivi et traitement manuel."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.deps import DbSession, require_permission
from app.models import DomainEvent, User
from app.schemas.rbac import DomainEventOut, EventStatsOut, ProcessResultOut
from app.services import (
    anchoring,  # noqa: F401  (abonnements aux événements du registre)
    events,
)

router = APIRouter(prefix="/events", tags=["événements"])

Manager = Depends(require_permission("events.manage"))


@router.get("/stats", response_model=EventStatsOut)
def event_stats(db: DbSession, user: User = Manager) -> EventStatsOut:
    return EventStatsOut(**events.stats(db, user.org_id))


@router.get("", response_model=list[DomainEventOut])
def list_events(
    db: DbSession,
    user: User = Manager,
    kind: str | None = None,
    pending: bool | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[DomainEvent]:
    stmt = select(DomainEvent).where(DomainEvent.org_id == user.org_id)
    if kind:
        stmt = stmt.where(DomainEvent.kind == kind)
    if pending is not None:
        stmt = stmt.where(DomainEvent.processed_at.is_(None) == pending)
    return list(db.scalars(stmt.order_by(DomainEvent.created_at.desc()).limit(limit)))


@router.post("/process", response_model=ProcessResultOut)
def process_events(db: DbSession, user: User = Manager) -> ProcessResultOut:
    """Traite les événements en attente de l'organisation de l'appelant uniquement."""
    result = events.process_pending(db, user.org_id)
    db.commit()
    return ProcessResultOut(**result)
