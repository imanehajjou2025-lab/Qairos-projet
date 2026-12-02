from fastapi import APIRouter

from app.api import (
    assets,
    audit_log,
    auth,
    business_services,
    graph,
    health,
    links,
    organizations,
    users,
    zones,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(users.router)
api_router.include_router(audit_log.router)
api_router.include_router(assets.router)
api_router.include_router(business_services.router)
api_router.include_router(zones.router)
api_router.include_router(links.dependencies_router)
api_router.include_router(links.flows_router)
api_router.include_router(graph.router)
