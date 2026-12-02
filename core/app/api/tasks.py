import uuid

from fastapi import APIRouter

from app.deps import CurrentOrg, DbSession, get_in_org
from app.models import Task
from app.schemas.crypto import TaskOut

router = APIRouter(prefix="/tasks", tags=["tâches"])


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: uuid.UUID, db: DbSession, org_id: CurrentOrg) -> Task:
    """Statut d'une tâche longue (scan, évaluation, import) de l'organisation."""
    return get_in_org(db, Task, task_id, org_id)
