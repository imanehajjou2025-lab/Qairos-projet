"""Application Celery (broker et résultats sur Valkey, protocole redis://)."""

from celery import Celery

from app.config import get_settings

_settings = get_settings()

celery_app = Celery(
    "qairos",
    broker=_settings.valkey_url,
    backend=_settings.valkey_url,
    include=["app.tasks.crypto", "app.tasks.events", "app.tasks.imports", "app.tasks.quantum"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    # Tests : exécution immédiate dans le processus (CELERY_EAGER=1).
    task_always_eager=_settings.celery_eager,
    task_eager_propagates=True,
)


@celery_app.task(name="qairos.ping")
def ping() -> str:
    return "pong"
