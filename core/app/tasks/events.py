"""Tâche Celery : traitement périodique des événements en attente (toutes organisations)."""

from app.db import get_sessionmaker
from app.services import (
    anchoring,  # noqa: F401  (abonnements aux événements du registre)
    events,
)
from app.tasks import celery_app


@celery_app.task(name="qairos.process_events")
def process_events() -> dict[str, int]:
    with get_sessionmaker()() as db:
        result = events.process_pending(db)
        db.commit()
    return result
