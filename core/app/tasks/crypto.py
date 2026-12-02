"""Tâches Celery du module cryptographique."""

import uuid

from app.db import get_sessionmaker
from app.services.crypto.scan import run_crypto_scan
from app.tasks import celery_app


@celery_app.task(name="qairos.crypto_scan")
def crypto_scan(task_id: str) -> str:
    with get_sessionmaker()() as db:
        run_crypto_scan(db, uuid.UUID(task_id))
    return task_id
