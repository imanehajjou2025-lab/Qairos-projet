"""Tâche Celery : évaluation Q-CLOCK d'une organisation."""

import uuid
from datetime import UTC, datetime

from app.db import get_sessionmaker
from app.models import Task, TaskStatus
from app.services.quantum import assess_org
from app.tasks import celery_app


@celery_app.task(name="qairos.quantum_assess")
def quantum_assess(task_id: str) -> str:
    with get_sessionmaker()() as db:
        task = db.get(Task, uuid.UUID(task_id))
        assert task is not None  # noqa: S101
        task.status, task.started_at = TaskStatus.RUNNING, datetime.now(UTC)
        db.commit()
        try:
            task.result = assess_org(db, task.org_id)
            task.status = TaskStatus.SUCCESS
        except Exception as exc:  # noqa: BLE001 - l'erreur est conservée dans la tâche
            db.rollback()
            task = db.get(Task, uuid.UUID(task_id))
            task.status, task.error = TaskStatus.FAILURE, f"{type(exc).__name__}: {exc}"[:500]
        task.finished_at = datetime.now(UTC)
        db.commit()
    return task_id
