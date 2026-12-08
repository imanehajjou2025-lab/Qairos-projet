"""Assistant IA : l'IA explique et recommande, le Core valide, un humain décide.

Toutes les sorties sont des brouillons (`source=ai`). Approuver un plan de migration est une action
humaine (`plan.approve`, refusée au compte de service) et n'exécute rien. Si le service IA est
absent, seules ces routes répondent par une erreur claire (503) ; le reste de QAIROS est intact.
"""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.db import get_sessionmaker
from app.deps import CurrentOrg, DbSession, client_ip, get_in_org, require_permission
from app.errors import conflict, unprocessable
from app.models import AiAnalysis, AiDraftStatus, AiRequest, MigrationPlan, PlanStatus, User
from app.services import ai as svc
from app.services import ai_context as ctx
from app.services import ai_gateway as gateway
from app.services import audit, dashboard

router = APIRouter(prefix="/ai", tags=["Assistant IA"])
Asker = Depends(require_permission("ai.use"))
PlanApprover = Depends(require_permission("plan.approve"))
LogReader = Depends(require_permission("auditlog.read"))

NL = chr(10)
EntityType = Literal["asset", "service", "technical_finding", "risk", "quantum_assessment",
                     "crypto_asset"]  # fmt: skip


class EntityRef(BaseModel):
    type: EntityType
    id: uuid.UUID


class AnalyzeIn(EntityRef):
    question: str | None = Field(default=None, max_length=2000)


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    entities: list[EntityRef] = Field(default_factory=list, max_length=10)


class SummaryIn(BaseModel):
    profile: Literal["rssi", "auditor", "executive", "analyst"] = "rssi"


class PlanIn(BaseModel):
    asset_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)


class ReviewIn(BaseModel):
    status: Literal["acknowledged", "dismissed"]


class DecisionIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_id: uuid.UUID
    kind: str
    status: str
    source: str
    answer: str
    recommendations: list[dict[str, Any]]
    missing_info: list[str]
    confidence: str | None
    limits: str | None
    verification: dict[str, Any]
    model: str | None
    created_at: datetime


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_id: uuid.UUID
    status: str
    source: str
    steps: list[dict[str, Any]]
    missing_info: list[str]
    confidence: str | None
    verification: dict[str, Any]
    model: str | None
    decided_by: uuid.UUID | None
    decided_at: datetime | None
    decision_note: str | None
    created_at: datetime


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    task: str
    status: str
    question: str | None
    bundle_sha256: str | None
    entity_refs: list[dict[str, Any]]
    model: str | None
    latency_ms: int | None
    error_code: str | None
    error_message: str | None
    created_at: datetime


def _run(fn, *args, **kwargs):  # type: ignore[no-untyped-def]
    try:
        return fn(*args, **kwargs)
    except svc.AiFailedError as exc:
        raise HTTPException(exc.status, exc.message) from exc


@router.get("/status")
def status(user: User = Asker) -> dict[str, Any]:
    """État du service IA (jamais en erreur : l'interface s'adapte à l'indisponibilité)."""
    return gateway.health()


Prepared = tuple[str, str, dict[str, Any], ctx.Bundle, str | None, bool]
# (tâche, chemin du service, contenu envoyé, bundle, question, plan ?)


def _prep_analyze(db: Any, user: User, body: AnalyzeIn) -> Prepared:
    b = ctx.Bundle()
    ctx.add_entity(db, user.org_id, b, body.type, body.id)
    bundle = b.build(organization_id=str(user.org_id), user_role=user.role.value, language="fr",
                     task="analyze", question=body.question)  # fmt: skip
    return "analyze", "/v1/analyze", bundle, b, body.question, False


def _prep_chat(db: Any, user: User, body: ChatIn) -> Prepared:
    b = ctx.Bundle()
    for e in body.entities:
        ctx.add_entity(db, user.org_id, b, e.type, e.id)
    bundle = b.build(organization_id=str(user.org_id), user_role=user.role.value, language="fr",
                     task="chat", question=body.question)  # fmt: skip
    return "chat", "/v1/chat", bundle, b, body.question, False


def _prep_summary(db: Any, user: User, body: SummaryIn) -> Prepared:
    """Synthèse : les indicateurs viennent du Core (tableaux de bord), l'IA les met en mots."""
    b = ctx.Bundle()
    for name, section in dashboard.build(db, user.org_id, body.profile)["sections"].items():
        b.engine_results.append({"name": f"dashboard.{name}", "entity": None, "value": None,
                                 "factors": section})  # fmt: skip
    bundle = b.build(organization_id=str(user.org_id), user_role=body.profile, language="fr",
                     task="summary", question=None)  # fmt: skip
    return "summary", "/v1/summary", bundle, b, None, False


def _prep_plan(db: Any, user: User, body: PlanIn) -> Prepared:
    b = ctx.Bundle()
    ctx.migration_context(db, user.org_id, b, body.asset_ids)
    if not b.entities:
        raise unprocessable("Aucun actif vulnérable au quantique à planifier")
    bundle = b.build(organization_id=str(user.org_id), user_role=user.role.value, language="fr",
                     task="migration_plan", question=None)  # fmt: skip
    return "migration_plan", "/v1/migration-plan", bundle, b, None, True


def _ask(db: Any, user: User, p: Prepared) -> Any:
    task, path, bundle, b, question, plan = p
    if plan:
        return _run(svc.propose_plan, db, user, bundle=bundle, b=b)
    return _run(svc.ask, db, user, task=task, path=path, bundle=bundle, b=b, question=question)


def _sse(event: str, data: Any) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return (f"event: {event}{NL}data: {payload}{NL}{NL}").encode()


def _stream_response(db: Any, user: User, p: Prepared, out: type[BaseModel]) -> StreamingResponse:
    """Relais SSE : start/delta/retry, puis `result` (brouillon validé par le Core) ou `error`.

    Les jetons (`delta`) ne sont qu'un aperçu : seul `result` fait foi. Une session de base propre
    au flux est utilisée (celle de la requête peut être fermée avant la fin du flux).
    """
    task, path, bundle, b, question, plan = p
    db.close()  # la préparation est terminée ; le flux ouvre sa propre session

    def events() -> Iterator[bytes]:
        session = get_sessionmaker()()
        gen = svc.stream(session, user, task=task, path=path, bundle=bundle, b=b,
                         question=question, plan=plan)  # fmt: skip
        try:
            for event, data in gen:
                if event == "result":
                    data = out.model_validate(data, from_attributes=True).model_dump(mode="json")
                yield _sse(event, data) if event != "ping" else b": ping" + NL.encode() * 2
        except HTTPException as exc:  # ex. contexte trop volumineux, avant tout appel au service
            yield _sse("error", {"status": exc.status_code, "message": str(exc.detail)})
        finally:
            gen.close()  # client parti : ferme le flux amont, le service annule la génération
            session.close()

    headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    return StreamingResponse(events(), media_type="text/event-stream", headers=headers)


@router.post("/analyze", response_model=AnalysisOut, status_code=201)
def analyze(body: AnalyzeIn, db: DbSession, user: User = Asker) -> AiAnalysis:
    return _ask(db, user, _prep_analyze(db, user, body))


@router.post("/chat", response_model=AnalysisOut, status_code=201)
def chat(body: ChatIn, db: DbSession, user: User = Asker) -> AiAnalysis:
    return _ask(db, user, _prep_chat(db, user, body))


@router.post("/summary", response_model=AnalysisOut, status_code=201)
def summary(body: SummaryIn, db: DbSession, user: User = Asker) -> AiAnalysis:
    return _ask(db, user, _prep_summary(db, user, body))


@router.post("/migration-plan", response_model=PlanOut, status_code=201)
def migration_plan(body: PlanIn, db: DbSession, user: User = Asker) -> MigrationPlan:
    """Plan de migration PQC proposé par l'IA, validé par les règles du Core (brouillon)."""
    return _ask(db, user, _prep_plan(db, user, body))


@router.post("/analyze/stream")
def analyze_stream(body: AnalyzeIn, db: DbSession, user: User = Asker) -> StreamingResponse:
    return _stream_response(db, user, _prep_analyze(db, user, body), AnalysisOut)


@router.post("/chat/stream")
def chat_stream(body: ChatIn, db: DbSession, user: User = Asker) -> StreamingResponse:
    return _stream_response(db, user, _prep_chat(db, user, body), AnalysisOut)


@router.post("/summary/stream")
def summary_stream(body: SummaryIn, db: DbSession, user: User = Asker) -> StreamingResponse:
    return _stream_response(db, user, _prep_summary(db, user, body), AnalysisOut)


@router.post("/migration-plan/stream")
def migration_plan_stream(body: PlanIn, db: DbSession, user: User = Asker) -> StreamingResponse:
    return _stream_response(db, user, _prep_plan(db, user, body), PlanOut)


@router.get("/analyses", response_model=list[AnalysisOut])
def list_analyses(
    db: DbSession, org_id: CurrentOrg, user: User = Asker, limit: int = Query(50, ge=1, le=200)
) -> list[AiAnalysis]:
    return list(
        db.scalars(
            select(AiAnalysis).where(AiAnalysis.org_id == org_id)
            .order_by(AiAnalysis.created_at.desc()).limit(limit)
        )
    )  # fmt: skip


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: uuid.UUID, db: DbSession, user: User = Asker) -> AiAnalysis:
    return get_in_org(db, AiAnalysis, analysis_id, user.org_id)


@router.post("/analyses/{analysis_id}/review", response_model=AnalysisOut)
def review_analysis(
    analysis_id: uuid.UUID, body: ReviewIn, request: Request, db: DbSession, user: User = Asker
) -> AiAnalysis:
    """Prise en compte ou rejet humain d'un brouillon (sans autre effet que l'état du brouillon)."""
    a = get_in_org(db, AiAnalysis, analysis_id, user.org_id)
    a.status = AiDraftStatus(body.status)
    a.reviewed_by, a.reviewed_at = user.id, datetime.now(UTC)
    audit.record(db, org_id=user.org_id, user_id=user.id, action="ai.analysis.review",
                 entity_type="ai_analysis", entity_id=a.id, payload={"status": body.status},
                 ip=client_ip(request))  # fmt: skip
    db.commit()
    return a


@router.get("/migration-plans", response_model=list[PlanOut])
def list_plans(db: DbSession, org_id: CurrentOrg, user: User = Asker) -> list[MigrationPlan]:
    return list(
        db.scalars(
            select(MigrationPlan).where(MigrationPlan.org_id == org_id)
            .order_by(MigrationPlan.created_at.desc()).limit(100)
        )
    )  # fmt: skip


@router.get("/migration-plans/{plan_id}", response_model=PlanOut)
def get_plan(plan_id: uuid.UUID, db: DbSession, user: User = Asker) -> MigrationPlan:
    return get_in_org(db, MigrationPlan, plan_id, user.org_id)


@router.post("/migration-plans/{plan_id}/approve", response_model=PlanOut)
def approve_plan(
    plan_id: uuid.UUID, body: DecisionIn, request: Request, db: DbSession, user: User = PlanApprover
) -> MigrationPlan:
    """Décision humaine (rssi / executive). Les étapes rejetées par le validateur ne sont jamais
    approuvées ; approuver n'exécute aucune migration."""
    plan = get_in_org(db, MigrationPlan, plan_id, user.org_id)
    svc.approve_plan(db, user, plan, body.note)
    audit.record(db, org_id=user.org_id, user_id=user.id, action="ai.plan.approve",
                 entity_type="migration_plan", entity_id=plan.id,
                 payload={"approved_steps": sum(1 for s in plan.steps if s.get("approved"))},
                 ip=client_ip(request))  # fmt: skip
    db.commit()
    return plan


@router.post("/migration-plans/{plan_id}/reject", response_model=PlanOut)
def reject_plan(
    plan_id: uuid.UUID, body: DecisionIn, request: Request, db: DbSession, user: User = PlanApprover
) -> MigrationPlan:
    plan = get_in_org(db, MigrationPlan, plan_id, user.org_id)
    if plan.status != PlanStatus.DRAFT:
        raise conflict("Ce plan a déjà été décidé")
    plan.status, plan.decided_by, plan.decision_note = PlanStatus.REJECTED, user.id, body.note
    plan.decided_at = datetime.now(UTC)
    audit.record(db, org_id=user.org_id, user_id=user.id, action="ai.plan.reject",
                 entity_type="migration_plan", entity_id=plan.id,
                 ip=client_ip(request))  # fmt: skip
    db.commit()
    return plan


@router.get("/requests", response_model=list[RequestOut])
def list_requests(
    db: DbSession, org_id: CurrentOrg, user: User = LogReader, limit: int = Query(100, ge=1, le=500)
) -> list[AiRequest]:
    """Traçabilité : qui a demandé quoi à l'IA, avec quel contexte (empreinte) et quel résultat."""
    return list(
        db.scalars(
            select(AiRequest).where(AiRequest.org_id == org_id)
            .order_by(AiRequest.created_at.desc()).limit(limit)
        )
    )  # fmt: skip
