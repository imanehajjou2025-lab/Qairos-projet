"""Application Celery (broker et résultats sur Valkey, protocole redis://)."""

from celery import Celery

from app.config import get_settings

_settings = get_settings()

celery_app = Celery(
    "qairos",
    broker=_settings.valkey_url,
    backend=_settings.valkey_url,
    include=[
        "app.tasks.anchor",
        "app.tasks.crypto",
        "app.tasks.events",
        "app.tasks.imports",
        "app.tasks.quantum",
    ],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_track_started=True,
    task_acks_late=True,
    # Worker tué en cours de tâche : le message non acquitté est remis en file après ce délai (les
    # tâches sont rejouables) au lieu de rester « en cours » pendant 1 h (défaut du transport).
    task_reject_on_worker_lost=True,
    broker_transport_options={"visibility_timeout": _settings.celery_visibility_timeout_seconds},
    worker_prefetch_multiplier=1,
    # Tests : exécution immédiate dans le processus (CELERY_EAGER=1).
    task_always_eager=_settings.celery_eager,
    task_eager_propagates=True,
    # Planification (worker lancé avec --beat) : événements, publication des ancrages, battement.
    beat_schedule={
        "process-events": {"task": "qairos.process_events", "schedule": 30.0},
        "anchor-publish": {"task": "qairos.anchor_publish", "schedule": 60.0},
        "anchor-heartbeat": {
            "task": "qairos.anchor_heartbeat",
            "schedule": _settings.anchor_heartbeat_hours * 3600.0,
        },
    },
)


@celery_app.task(name="qairos.ping")
def ping() -> str:
    return "pong"
