import uuid

from fastapi import APIRouter

from app.deps import CurrentOrg, DbSession, get_in_org
from app.models import BusinessService
from app.schemas.assets import Graph
from app.services.graph import build_graph

router = APIRouter(prefix="/graph", tags=["cartographie"])


@router.get("", response_model=Graph)
def get_graph(db: DbSession, org_id: CurrentOrg, service_id: uuid.UUID | None = None) -> Graph:
    """Graphe de l'organisation ; avec `service_id`, seulement ce qui supporte ce service."""
    if service_id is not None:
        get_in_org(db, BusinessService, service_id, org_id)
    return build_graph(db, org_id, service_id)
