"""Tâche Celery : import d'un paquet de laboratoire."""

import uuid

import app.connectors.importers  # noqa: F401 - enregistre les importeurs
from app.db import get_sessionmaker
from app.services.package_import import run_import
from app.tasks import celery_app


@celery_app.task(name="qairos.import_package")
def import_package(batch_id: str) -> str:
    with get_sessionmaker()() as db:
        run_import(db, uuid.UUID(batch_id))
    return batch_id
