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
from sqlalchemy import or_, select

from app.api.quantum import ScenarioIn
from app.api.remediations import RemediationOut
from app.api.remediations import _out as remediation_out
from app.db import get_sessionmaker
from app.deps import CurrentOrg, DbSession, client_ip, get_in_org, require_permission
from app.engines.quantum.risk_engine.mosca import ParameterError
from app.errors import conflict, forbidden, not_found, unprocessable
from app.models import (
    AiAnalysis,
    AiDraftStatus,
    AiRequest,
    Asset,
    MigrationPlan,
    PlanStatus,
    Remediation,
    Risk,
    TechnicalFinding,
    User,
)
from app.services import ai as svc
from app.services import ai_context as ctx
from app.services import ai_gateway as gateway
from app.services import audit, dashboard
from app.services import remediation as remediation_svc

router = APIRouter(prefix="/ai", tags=["Assistant IA"])
Asker = Depends(require_permission("ai.use"))
RemediationCreator = Depends(require_permission("risk.write"))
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
    # Profil de la synthèse : celui de l'appelant par défaut ; un autre profil n'est accordé que
    # s'il ne montre rien de plus que ce que le rôle de l'appelant peut déjà voir.
    profile: Literal["rssi", "auditor", "executive", "analyst"] | None = None


ReportKind = Literal["compliance_gaps", "risk_impact", "audit_prep"]
REPORT_SECTION = {"compliance_gaps": "compliance", "risk_impact": "risks", "audit_prep": "audits"}


class ReportIn(BaseModel):
    kind: ReportKind
    framework_id: uuid.UUID | None = None  # écarts de conformité : un référentiel, sinon tous
    question: str | None = Field(default=None, max_length=2000)


class ScenariosIn(BaseModel):
    """Scénarios « et si » Q-CLOCK à faire expliquer : calculés par le Core, jamais par l'IA."""

    asset_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    scenarios: list[ScenarioIn] = Field(min_length=1, max_length=6)
    question: str | None = Field(default=None, max_length=2000)


class PathsIn(BaseModel):
    source_id: uuid.UUID
    target_id: uuid.UUID
    isolate_asset_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    max_depth: int = Field(default=6, ge=1, le=8)
    question: str | None = Field(default=None, max_length=2000)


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
    citations: list[dict[str, Any]] = Field(default_factory=list)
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


def _visible_sections(user: User) -> set[str]:
    return set(dashboard.SECTIONS.get(user.role.value, ()))


def _prep_summary(db: Any, user: User, body: SummaryIn) -> Prepared:
    """Synthèse : les indicateurs viennent du Core (tableaux de bord), l'IA les met en mots.
    Seules les sections que le rôle de l'appelant peut déjà voir sont transmises."""
    profile = body.profile or user.role.value
    if profile not in dashboard.SECTIONS or not set(
        dashboard.SECTIONS[profile]
    ) <= _visible_sections(user):
        raise forbidden()  # ce profil montrerait des données hors des droits du rôle
    b = ctx.Bundle()
    for name, section in dashboard.build(db, user.org_id, profile)["sections"].items():
        b.engine_results.append({"name": f"dashboard.{name}", "entity": None, "value": None,
                                 "factors": section})  # fmt: skip
    bundle = b.build(organization_id=str(user.org_id), user_role=profile, language="fr",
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


def _prep_report(db: Any, user: User, body: ReportIn) -> Prepared:
    """Rapport GRC adapté au rôle ; refusé si sa section est hors des droits du rôle."""
    if REPORT_SECTION[body.kind] not in _visible_sections(user):
        raise forbidden()
    b = ctx.Bundle()
    if body.kind == "compliance_gaps":
        ctx.compliance_context(db, user.org_id, b, body.framework_id)
    elif body.kind == "risk_impact":
        ctx.risks_context(db, user.org_id, b)
    else:
        ctx.audit_context(db, user.org_id, b)
    task = body.kind.replace("_", "-")
    bundle = b.build(organization_id=str(user.org_id), user_role=user.role.value, language="fr",
                     task=task, question=body.question)  # fmt: skip
    return task, f"/v1/{task}", bundle, b, body.question, False


def _prep_scenarios(db: Any, user: User, body: ScenariosIn) -> Prepared:
    b = ctx.Bundle()
    try:
        ctx.scenarios_context(
            db,
            user.org_id,
            b,
            body.asset_ids,
            [s.model_dump(exclude_none=True) for s in body.scenarios],
        )
    except ParameterError as exc:
        raise unprocessable(str(exc)) from exc
    bundle = b.build(organization_id=str(user.org_id), user_role=user.role.value, language="fr",
                     task="explain-scenarios", question=body.question)  # fmt: skip
    return "explain-scenarios", "/v1/explain-scenarios", bundle, b, body.question, False


def _prep_paths(db: Any, user: User, body: PathsIn) -> Prepared:
    if body.source_id == body.target_id:
        raise unprocessable("La source et la cible doivent être différentes")
    for asset_id in (body.source_id, body.target_id, *body.isolate_asset_ids):
        get_in_org(db, Asset, asset_id, user.org_id)  # 404 hors organisation
    b = ctx.Bundle()
    ctx.paths_context(db, user.org_id, b, body.source_id, body.target_id,
                      body.isolate_asset_ids, body.max_depth)  # fmt: skip
    bundle = b.build(organization_id=str(user.org_id), user_role=user.role.value, language="fr",
                     task="explain-paths", question=body.question)  # fmt: skip
    return "explain-paths", "/v1/explain-paths", bundle, b, body.question, False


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


@router.post("/report", response_model=AnalysisOut, status_code=201)
def report(body: ReportIn, db: DbSession, user: User = Asker) -> AiAnalysis:
    """Rapport GRC (écarts de conformité, risques et impacts, préparation d'audit) fondé sur les
    moteurs du Core et limité aux sections que le rôle de l'appelant peut voir."""
    return _ask(db, user, _prep_report(db, user, body))


@router.post("/explain-scenarios", response_model=AnalysisOut, status_code=201)
def explain_scenarios(body: ScenariosIn, db: DbSession, user: User = Asker) -> AiAnalysis:
    """Explique des scénarios « et si » Q-CLOCK (le moteur les calcule, l'IA les commente)."""
    return _ask(db, user, _prep_scenarios(db, user, body))


@router.post("/explain-paths", response_model=AnalysisOut, status_code=201)
def explain_paths(body: PathsIn, db: DbSession, user: User = Asker) -> AiAnalysis:
    """Explique les chemins d'attaque entre deux actifs et l'effet d'un isolement."""
    return _ask(db, user, _prep_paths(db, user, body))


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


# Rapports bâtis sur des sections propres à un rôle : lisibles par leur seul auteur.
PERSONAL_KINDS = ("summary", "compliance-gaps", "risk-impact", "audit-prep")


def _readable(db: Any, user: User, analysis_id: uuid.UUID) -> AiAnalysis:
    a = get_in_org(db, AiAnalysis, analysis_id, user.org_id)
    if a.kind in PERSONAL_KINDS and a.created_by != user.id:
        raise not_found()
    return a


@router.get("/analyses", response_model=list[AnalysisOut])
def list_analyses(
    db: DbSession, org_id: CurrentOrg, user: User = Asker, limit: int = Query(50, ge=1, le=200)
) -> list[AiAnalysis]:
    return list(
        db.scalars(
            select(AiAnalysis).where(AiAnalysis.org_id == org_id)
            .where(or_(AiAnalysis.kind.not_in(PERSONAL_KINDS), AiAnalysis.created_by == user.id))
            .order_by(AiAnalysis.created_at.desc()).limit(limit)
        )
    )  # fmt: skip


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: uuid.UUID, db: DbSession, user: User = Asker) -> AiAnalysis:
    return _readable(db, user, analysis_id)


@router.post(
    "/analyses/{analysis_id}/recommendations/{index}/remediation",
    response_model=RemediationOut,
    status_code=201,
)
def recommendation_to_remediation(
    analysis_id: uuid.UUID, index: int, request: Request, db: DbSession,
    user: User = RemediationCreator, _ai: User = Asker,
) -> Any:  # fmt: skip
    """Transforme une recommandation de l'IA en remédiation (source = ai, sans responsable ni
    échéance) : action humaine, la décision d'agir reste à la personne qui la déclenche."""
    a = _readable(db, user, analysis_id)
    if index < 0 or index >= len(a.recommendations):
        raise not_found()
    rec = a.recommendations[index]
    if rec.get("remediation_id"):
        raise conflict("Cette recommandation a déjà été transformée en remédiation")
    if rec.get("verified") is False:
        raise unprocessable("Recommandation non vérifiée : ses références n'existent pas")
    refs = {r["type"]: r["id"] for r in rec.get("refs", [])}
    finding, risk = refs.get("technical_finding"), refs.get("risk")
    for model, ref in ((TechnicalFinding, finding), (Risk, risk)):
        if ref:
            get_in_org(db, model, uuid.UUID(ref), user.org_id)
    hypotheses = [f"Hypothèse : {x}" for x in rec.get("assumptions", [])]
    notes = [str(rec.get("rationale") or "").strip(), *hypotheses]
    r = Remediation(
        org_id=user.org_id, created_by=user.id, source="ai", title=str(rec["title"])[:300],
        description="\n".join(n for n in notes if n)[:8000] or None,
        finding_id=uuid.UUID(finding) if finding else None,
        risk_id=uuid.UUID(risk) if risk else None,
    )  # fmt: skip
    db.add(r)
    db.flush()
    remediation_svc.log(db, r, "create", user, from_ai_analysis=str(a.id), recommendation=index)
    a.recommendations = [
        {**x, "remediation_id": str(r.id)} if i == index else x
        for i, x in enumerate(a.recommendations)
    ]  # fmt: skip
    audit.record(db, org_id=user.org_id, user_id=user.id, action="ai.recommendation.remediation",
                 entity_type="remediation", entity_id=r.id,
                 payload={"analysis": str(a.id), "index": index},
                 ip=client_ip(request))  # fmt: skip
    db.commit()
    return remediation_out(r)


@router.post("/analyses/{analysis_id}/review", response_model=AnalysisOut)
def review_analysis(
    analysis_id: uuid.UUID, body: ReviewIn, request: Request, db: DbSession, user: User = Asker
) -> AiAnalysis:
    """Prise en compte ou rejet humain d'un brouillon (sans autre effet que l'état du brouillon)."""
    a = _readable(db, user, analysis_id)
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
