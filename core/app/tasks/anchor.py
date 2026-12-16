"""Tâches Celery d'ancrage externe : publication (avec reprise) et battement périodique."""

from app.db import get_sessionmaker
from app.services import anchoring
from app.tasks import celery_app


@celery_app.task(name="qairos.anchor_publish")
def anchor_publish() -> dict[str, int]:
    with get_sessionmaker()() as db:
        res = anchoring.publish_pending(db)
        if "ots" in anchoring.sinks_enabled():
            res |= {f"ots_{k}": v for k, v in anchoring.ots_upgrade_pending(db).items()}
        return res


@celery_app.task(name="qairos.anchor_heartbeat")
def anchor_heartbeat() -> int:
    with get_sessionmaker()() as db:
        return anchoring.enqueue_heartbeats(db)
