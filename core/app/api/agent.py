# ruff: noqa: E501
"""API réservée aux agents scanners (préfixe /api/v1/agent).

Authentification : `Authorization: Bearer qagt_…` + `X-Qairos-Timestamp` + `X-Qairos-Nonce` (anti-rejeu).
L'agent initie toutes les communications ; il ne reçoit jamais de commande, seulement un job à
schéma strict dont il revalide outil et cible."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Header, Request, Response, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.config import get_settings
from app.deps import DbSession, client_ip
from app.errors import bad_request, unauthorized
from app.models import ScannerAgent, Scope
from app.models.scanning import ScanJob
from app.services import scanning

router = APIRouter(prefix="/agent", tags=["agent"])
_bearer = HTTPBearer(auto_error=False)


def current_agent(
    request: Request,
    db: DbSession,
    cred: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    x_qairos_timestamp: Annotated[str | None, Header()] = None,
    x_qairos_nonce: Annotated[str | None, Header()] = None,
) -> ScannerAgent:
    if cred is None:
        raise unauthorized("Jeton d'agent requis")
    try:
        agent = scanning.authenticate_agent(db, cred.credentials, x_qairos_timestamp, x_qairos_nonce, client_ip(request))
    except Exception:
        db.rollback()
        raise
    db.commit()  # enregistre le nonce même si la suite échoue (un nonce n'est jamais réutilisable)
    return agent


Agent = Annotated[ScannerAgent, Depends(current_agent)]


class Hello(BaseModel):
    version: str = Field(max_length=50)
    hostname: str = Field(max_length=200)


class FailIn(BaseModel):
    error: str = Field(max_length=1000)
    retryable: bool = False


def _job_payload(db: DbSession, job: ScanJob) -> dict[str, Any]:
    s = get_settings()
    scope = db.get(Scope, job.scope_id)
    return {
        "job_id": str(job.id), "tool": job.tool, "target": job.target, "params": job.params,
        "scope": {"id": str(job.scope_id), "targets": scope.targets if scope else [],
                  "exclusions": scope.exclusions if scope else []},
        "lease_seconds": s.scan_lease_seconds, "report_max_bytes": s.scan_report_max_mb * 2**20,
        "attempt": job.attempts,
    }  # fmt: skip


@router.post("/hello")
def hello(body: Hello, db: DbSession, agent: Agent) -> dict[str, Any]:
    agent.version, agent.hostname = body.version, body.hostname
    db.commit()
    return {"agent_id": str(agent.id), "name": agent.name, "allowed_tools": agent.allowed_tools}


@router.post("/claim", response_model=None)
def claim(db: DbSession, agent: Agent) -> Any:
    job = scanning.claim(db, agent)
    db.commit()
    if job is None:
        return Response(status_code=204)
    return _job_payload(db, job)


@router.post("/jobs/{job_id}/heartbeat")
def heartbeat(job_id: uuid.UUID, db: DbSession, agent: Agent) -> dict[str, Any]:
    job = scanning.own_job(db, agent, job_id)
    keep = scanning.heartbeat(db, agent, job)
    db.commit()
    return {"continue": keep}


@router.post("/jobs/{job_id}/fail", status_code=204)
def fail(job_id: uuid.UUID, body: FailIn, db: DbSession, agent: Agent) -> None:
    job = scanning.own_job(db, agent, job_id)
    scanning.fail(db, agent, job, body.error, body.retryable)
    db.commit()


@router.post("/jobs/{job_id}/report", status_code=202)
async def report(
    job_id: uuid.UUID,
    db: DbSession,
    agent: Agent,
    file: UploadFile = File(...),  # noqa: B008
    sha256: str = Form(..., pattern=r"^[0-9a-fA-F]{64}$"),
    tool_version: str = Form(default="", max_length=100),
) -> dict[str, Any]:
    job = scanning.own_job(db, agent, job_id)
    limit = get_settings().scan_report_max_mb * 2**20
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise bad_request(f"Rapport trop volumineux (maximum {get_settings().scan_report_max_mb} Mo)")
    batch = scanning.receive_report(db, agent, job, data, sha256, tool_version)
    db.commit()
    from app.tasks.imports import import_package as import_task

    import_task.delay(str(batch.id))
    return {"job_id": str(job.id), "import_id": str(batch.id), "status": job.status}
