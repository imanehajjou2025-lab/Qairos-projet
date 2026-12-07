from fastapi import APIRouter

from app.api import (
    access,
    assets,
    audit_log,
    auth,
    business_services,
    crypto,
    events,
    evidence,
    exposure,
    findings,
    graph,
    health,
    imports,
    links,
    observations,
    organizations,
    quantum,
    reference,
    roles,
    scopes,
    tasks,
    users,
    zones,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(users.router)
api_router.include_router(audit_log.router)
api_router.include_router(events.router)
api_router.include_router(exposure.router)
api_router.include_router(findings.router)
api_router.include_router(quantum.router)
api_router.include_router(evidence.router)
api_router.include_router(imports.router)
api_router.include_router(reference.router)
api_router.include_router(roles.router)
api_router.include_router(roles.permissions_router)
api_router.include_router(roles.sod_router)
api_router.include_router(access.analysis_router)
api_router.include_router(access.reviews_router)
api_router.include_router(assets.router)
api_router.include_router(business_services.router)
api_router.include_router(zones.router)
api_router.include_router(links.dependencies_router)
api_router.include_router(links.flows_router)
api_router.include_router(graph.router)
api_router.include_router(scopes.router)
api_router.include_router(observations.router)
api_router.include_router(crypto.router)
api_router.include_router(tasks.router)
