"""Tâches Celery d'ancrage externe : publication (avec reprise) et battement périodique."""

from app.db import get_sessionmaker
from app.services import anchoring
from app.tasks import celery_app


@celery_app.task(name="qairos.anchor_publish")
def anchor_publish() -> dict[str, int]:
    with get_sessionmaker()() as db:
        return anchoring.publish_pending(db)


@celery_app.task(name="qairos.anchor_heartbeat")
def anchor_heartbeat() -> int:
    with get_sessionmaker()() as db:
        return anchoring.enqueue_heartbeats(db)
