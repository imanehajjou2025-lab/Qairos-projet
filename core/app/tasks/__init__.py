"""Application Celery (broker et résultats sur Valkey, protocole redis://)."""

from celery import Celery

from app.config import get_settings

_settings = get_settings()

celery_app = Celery("qairos", broker=_settings.valkey_url, backend=_settings.valkey_url)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)


@celery_app.task(name="qairos.ping")
def ping() -> str:
    return "pong"
