# ruff: noqa: E501
"""Scans pilotés par agent : demande, approbation humaine, suivi (côté utilisateur)
et gestion des agents. L'API réservée aux agents est dans `app/api/agent.py`."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import DbSession, get_in_org, require_permission
from app.errors import not_found
from app.models import ScanJob, ScannerAgent, Scope, User
from app.services import scanning

router = APIRouter(tags=["scans"])
Collector = Depends(require_permission("collection.run"))
Approver = Depends(require_permission("scans.approve"))
AgentAdmin = Depends(require_permission("agents.manage"))


class JobIn(BaseModel):
    scope_id: uuid.UUID
    tool: str = Field(max_length=30)
    target: str = Field(min_length=1, max_length=253)
    params: dict[str, Any] = Field(default_factory=dict)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scope_id: uuid.UUID
    tool: str
    target: str
    params: dict[str, Any]
    status: str
    requested_by: uuid.UUID | None
    approved_by: uuid.UUID | None
    approved_at: datetime | None
    agent_id: uuid.UUID | None
    attempts: int
    import_id: uuid.UUID | None
    tool_version: str | None
    report_sha256: str | None
    report_bytes: int | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class AgentIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    tools: list[str] = Field(min_length=1)


class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    token_hint: str
    allowed_tools: list[str]
    revoked_at: datetime | None
    last_seen_at: datetime | None
    last_ip: str | None
    version: str | None
    hostname: str | None
    created_at: datetime


class AgentCreated(AgentOut):
    token: str  # affiché UNE seule fois ; seule son empreinte est conservée


def _job(db: DbSession, user: User, job_id: uuid.UUID) -> ScanJob:
    return scanning.refresh(db, get_in_org(db, ScanJob, job_id, user.org_id))


@router.post("/scan-jobs", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def create_job(body: JobIn, db: DbSession, request: Request, user: User = Collector) -> ScanJob:
    scope = db.get(Scope, body.scope_id)
    if scope is None or scope.org_id != user.org_id:
        raise not_found()
    job = scanning.create_job(db, user, scope, body.tool, body.target, body.params)
    db.commit()
    return job


@router.get("/scan-jobs", response_model=list[JobOut])
def list_jobs(db: DbSession, user: User = Collector, limit: int = 100) -> list[ScanJob]:
    rows = list(db.scalars(select(ScanJob).where(ScanJob.org_id == user.org_id)
                           .order_by(ScanJob.created_at.desc()).limit(min(max(limit, 1), 500))))  # fmt: skip
    for job in rows:
        scanning.refresh(db, job)
    db.commit()
    return rows


@router.get("/scan-jobs/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, db: DbSession, user: User = Collector) -> ScanJob:
    job = _job(db, user, job_id)
    db.commit()
    return job


@router.post("/scan-jobs/{job_id}/approve", response_model=JobOut)
def approve(job_id: uuid.UUID, db: DbSession, user: User = Approver) -> ScanJob:
    job = _job(db, user, job_id)
    scanning.approve_job(db, user, job, db.get(Scope, job.scope_id))
    db.commit()
    return job


@router.post("/scan-jobs/{job_id}/reject", response_model=JobOut)
def reject(job_id: uuid.UUID, db: DbSession, user: User = Approver) -> ScanJob:
    job = _job(db, user, job_id)
    scanning.reject_job(db, user, job)
    db.commit()
    return job


@router.post("/scan-jobs/{job_id}/cancel", response_model=JobOut)
def cancel(job_id: uuid.UUID, db: DbSession, user: User = Collector) -> ScanJob:
    job = _job(db, user, job_id)
    scanning.cancel_job(db, user, job)
    db.commit()
    return job


@router.post("/scanner-agents", response_model=AgentCreated, status_code=status.HTTP_201_CREATED)
def register(body: AgentIn, db: DbSession, request: Request, user: User = AgentAdmin) -> dict[str, Any]:
    agent, token = scanning.register_agent(db, user, body.name, body.tools)
    db.commit()
    return {**AgentOut.model_validate(agent).model_dump(), "token": token}


@router.get("/scanner-agents", response_model=list[AgentOut])
def list_agents(db: DbSession, user: User = AgentAdmin) -> list[ScannerAgent]:
    return list(db.scalars(select(ScannerAgent).where(ScannerAgent.org_id == user.org_id)
                           .order_by(ScannerAgent.created_at)))  # fmt: skip


@router.post("/scanner-agents/{agent_id}/revoke", response_model=AgentOut)
def revoke(agent_id: uuid.UUID, db: DbSession, user: User = AgentAdmin) -> ScannerAgent:
    agent = get_in_org(db, ScannerAgent, agent_id, user.org_id)
    scanning.revoke_agent(db, user, agent)
    db.commit()
    return agent
