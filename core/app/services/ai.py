"""Orchestration IA : le Core construit le contexte, appelle l'IA, **valide** puis enregistre un
brouillon. L'IA explique, analyse et recommande ; elle ne décide rien et n'exécute rien.

Chaque interaction est tracée (`ai_requests` : qui, quelle tâche, empreinte du contexte, résultat)
et auditée. Une indisponibilité de l'IA n'affecte aucun autre module.
"""

import hashlib
import json
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.engines.ai import AssetFacts, PlanStep, filter_refs, validate_plan
from app.errors import conflict, unprocessable
from app.models import (
    AiAnalysis,
    AiDraftStatus,
    AiRequest,
    AiRequestStatus,
    Asset,
    CryptoAsset,
    MigrationPlan,
    PlanStatus,
    QuantumAssessment,
    User,
)
from app.schemas.ai import AiAnswer, PlanAnswer
from app.services import ai_context as ctx
from app.services import ai_gateway as gateway
from app.services import ai_numbers as numbers
from app.services import audit


class AiFailedError(Exception):
    """Échec côté IA (indisponible, réponse invalide) : message en français pour l'utilisateur."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


def _trace(db: Session, user: User, task: str, question: str | None, bundle: dict[str, Any],
           request_id: uuid.UUID) -> AiRequest:  # fmt: skip
    row = AiRequest(
        id=request_id, org_id=user.org_id, user_id=user.id, task=task,
        status=AiRequestStatus.ERROR, question=(question or "")[:2000] or None,
        bundle_sha256=ctx.fingerprint(bundle),
        entity_refs=[{"type": e["type"], "id": e["id"]} for e in bundle["context"]["entities"]],
    )  # fmt: skip
    db.add(row)
    db.flush()
    return row


def _finish(db: Session, user: User, row: AiRequest, status: AiRequestStatus, started: float,
            *, model: str | None = None, body: Any = None, code: str | None = None,
            message: str | None = None) -> None:  # fmt: skip
    row.status, row.model = status, model
    row.latency_ms = int((time.monotonic() - started) * 1000)
    row.error_code, row.error_message = code, (message or "")[:500] or None
    if body is not None:
        row.response_sha256 = hashlib.sha256(
            json.dumps(body, sort_keys=True, default=str).encode()
        ).hexdigest()
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action=f"ai.{row.task}",
        entity_type="ai_request", entity_id=row.id,
        payload={"status": status.value, "model": model, "error": code},
    )  # fmt: skip
    db.commit()  # la trace est conservée même quand l'appel échoue


def _begin(
    db: Session, user: User, task: str, bundle: dict[str, Any], question: str | None,
    request_id: uuid.UUID,
) -> tuple[AiRequest, dict[str, Any], float]:  # fmt: skip
    ctx.check_size(bundle, get_settings().ai_max_context_bytes)
    # contrat v1.1 : l'identité de l'utilisateur sert aux quotas du service IA (par org et par user)
    bundle = json.loads(json.dumps({**bundle, "user_id": str(user.id)}, default=str))
    return _trace(db, user, task, question, bundle, request_id), bundle, time.monotonic()


def _fail(db: Session, user: User, row: AiRequest, started: float, exc: Exception) -> AiFailedError:
    """Trace l'échec d'un appel au service IA et renvoie l'erreur utilisateur correspondante."""
    if isinstance(exc, gateway.AiUnavailableError):
        _finish(
            db, user, row, AiRequestStatus.UNAVAILABLE, started, code=exc.code, message=exc.message
        )
        return AiFailedError(503, f"Assistant IA indisponible : {exc.message}")
    assert isinstance(exc, gateway.AiProtocolError)  # noqa: S101
    _finish(db, user, row, AiRequestStatus.ERROR, started, code=exc.code, message=exc.message)
    if exc.code == "quota_exceeded":  # limite de consommation du service IA (par org / user)
        return AiFailedError(429, f"Quota IA atteint : {exc.message}")
    return AiFailedError(502, f"Erreur du service IA : {exc.message}")


def _call(
    db: Session,
    user: User,
    task: str,
    path: str,
    bundle: dict[str, Any],
    question: str | None,
    request_id: uuid.UUID,
) -> tuple[AiRequest, dict[str, Any], float]:
    row, bundle, started = _begin(db, user, task, bundle, question, request_id)
    try:
        body = gateway.call(path, bundle)
    except (gateway.AiUnavailableError, gateway.AiProtocolError) as exc:
        raise _fail(db, user, row, started, exc) from exc
    return row, body, started


def _reject(db: Session, user: User, row: AiRequest, started: float, body: Any, why: str) -> None:
    _finish(db, user, row, AiRequestStatus.REJECTED, started, body=body, code="invalid_output",
            message=why)  # fmt: skip
    raise AiFailedError(502, f"Sortie du service IA rejetée : {why}")


def _verified_recommendations(answer: AiAnswer, allowed: set[tuple[str, str]]) -> tuple[list, dict]:
    recs, rejected_refs, unverified = [], [], 0
    for rec in answer.recommendations:
        kept, bad = filter_refs([r.model_dump() for r in rec.refs], allowed)
        rejected_refs.extend(bad)
        item = rec.model_dump()
        item["refs"] = kept
        item["verified"] = (
            bool(kept) or not rec.refs
        )  # toutes les références inventées → non vérifiée
        unverified += 0 if item["verified"] else 1
        recs.append(item)
    return recs, {"rejected_refs": rejected_refs, "unverified_recommendations": unverified}


def ask(db: Session, user: User, *, task: str, path: str, bundle: dict[str, Any], b: ctx.Bundle,
        question: str | None) -> AiAnalysis:  # fmt: skip
    """analyse / chat / synthèse → brouillon d'analyse validé."""
    request_id = uuid.uuid4()
    bundle = {**bundle, "request_id": str(request_id)}
    row, body, started = _call(db, user, task, path, bundle, question, request_id)
    return accept_answer(db, user, row, started, body, b, task)


def accept_answer(db: Session, user: User, row: AiRequest, started: float, body: Any,
                  b: ctx.Bundle, task: str) -> AiAnalysis:  # fmt: skip
    """Validation par le Core de la sortie du service (schéma, références) puis brouillon."""
    try:
        answer = AiAnswer.model_validate(body)
    except ValidationError as exc:
        _reject(
            db, user, row, started, body, f"schéma non conforme ({exc.error_count()} erreur(s))"
        )
    recs, verification = _verified_recommendations(answer, b.refs)
    cited = [c.model_dump() for c in answer.citations]
    verification["rejected_citations"] = len(cited)  # aucun document n'est fourni à ce stade
    # l'IA n'invente ni ne calcule aucun chiffre : tout nombre absent des données est signalé
    texts = [answer.answer, *[r.rationale for r in answer.recommendations]]
    invented = numbers.unsupported(texts, b.entities, b.engine_results, row.question or "")
    verification["unsupported_numbers"] = invented
    missing = list(answer.missing_info)
    confidence = answer.confidence
    if invented:
        missing.append(
            f"Nombre(s) absent(s) des données du moteur : {', '.join(invented)} (à vérifier)."
        )
        confidence = "low"
    analysis = AiAnalysis(
        org_id=user.org_id, request_id=row.id, kind=task, status=AiDraftStatus.DRAFT,
        answer=answer.answer, recommendations=recs, citations=[], missing_info=missing,
        confidence=confidence, limits=answer.limits, verification=verification,
        model=answer.model, created_by=user.id,
    )  # fmt: skip
    db.add(analysis)
    _finish(db, user, row, AiRequestStatus.OK, started, model=answer.model, body=body)
    return analysis


def _facts(db: Session, org: uuid.UUID, b: ctx.Bundle) -> dict[str, AssetFacts]:
    facts: dict[str, AssetFacts] = {}
    ids = [uuid.UUID(e["id"]) for e in b.entities if e["type"] == "asset"]
    assets = {
        a.id: a for a in db.scalars(select(Asset).where(Asset.org_id == org, Asset.id.in_(ids)))
    }
    qas = {q.asset_id: q for q in db.scalars(
        select(QuantumAssessment).where(QuantumAssessment.org_id == org,
                                        QuantumAssessment.asset_id.in_(ids)))}  # fmt: skip
    vulnerable = ctx.vulnerable_asset_ids(db, org)
    usages: dict[uuid.UUID, set[str]] = {}
    for aid, usage in db.execute(
        select(CryptoAsset.asset_id, CryptoAsset.usage).where(
            CryptoAsset.org_id == org, CryptoAsset.asset_id.in_(ids),
            CryptoAsset.quantum_vulnerable.is_(True), CryptoAsset.retired_at.is_(None),
        )
    ):  # fmt: skip
        usages.setdefault(aid, set()).add(str(usage))
    for aid, a in assets.items():
        q = qas.get(aid)
        facts[str(aid)] = AssetFacts(
            dgssi_level=a.dgssi_level, deadline=q.deadline_date if q else None,
            late=bool(q and q.late), vulnerable=aid in vulnerable,
            usages=frozenset(usages.get(aid, ())),
        )  # fmt: skip
    return facts


def propose_plan(
    db: Session, user: User, *, bundle: dict[str, Any], b: ctx.Bundle
) -> MigrationPlan:
    request_id = uuid.uuid4()
    bundle = {**bundle, "request_id": str(request_id)}
    row, body, started = _call(db, user, "migration_plan", "/v1/migration-plan", bundle, None,
                               request_id)  # fmt: skip
    return accept_plan(db, user, row, started, body, b)


def accept_plan(db: Session, user: User, row: AiRequest, started: float, body: Any,
                b: ctx.Bundle) -> MigrationPlan:  # fmt: skip
    try:
        answer = PlanAnswer.model_validate(body)
    except ValidationError as exc:
        _reject(
            db, user, row, started, body, f"schéma non conforme ({exc.error_count()} erreur(s))"
        )
    facts = _facts(db, user.org_id, b)
    steps = [PlanStep(s.order, s.asset_id, s.target_algorithm, s.planned_start, s.planned_end,
                      tuple(s.depends_on)) for s in answer.steps]  # fmt: skip
    verdicts = validate_plan(steps, facts)
    stored, rejected_refs = [], []
    for s, v in zip(answer.steps, verdicts, strict=True):
        kept, bad = filter_refs([r.model_dump() for r in s.refs], b.refs)
        rejected_refs.extend(bad)
        item = s.model_dump(mode="json")
        item["refs"] = kept
        item["validation"] = {"ok": v.ok, "errors": v.errors, "warnings": v.warnings}
        stored.append(item)
    ok_count = sum(1 for v in verdicts if v.ok)
    plan = MigrationPlan(
        org_id=user.org_id, request_id=row.id, status=PlanStatus.DRAFT, steps=stored,
        missing_info=answer.missing_info, confidence=answer.confidence,
        verification={"steps": len(stored), "valid": ok_count, "rejected": len(stored) - ok_count,
                      "rejected_refs": rejected_refs},
        model=answer.model, created_by=user.id,
    )  # fmt: skip
    db.add(plan)
    _finish(db, user, row, AiRequestStatus.OK, started, model=answer.model, body=body)
    return plan


def stream(
    db: Session, user: User, *, task: str, path: str, bundle: dict[str, Any], b: ctx.Bundle,
    question: str | None, plan: bool = False,
) -> Iterator[tuple[str, Any]]:  # fmt: skip
    """Même chaîne que `ask` / `propose_plan`, avec relais des événements du service IA.

    `result` n'est émis qu'**après** la validation et l'enregistrement du brouillon par le Core ;
    le résultat brut du service n'est jamais relayé. Fermer ce générateur (client parti) ferme la
    connexion amont : le service annule la génération. L'interaction est tracée dans tous les cas.
    """
    request_id = uuid.uuid4()
    bundle = {**bundle, "request_id": str(request_id)}
    row, bundle, started = _begin(db, user, task, bundle, question, request_id)
    finished = False

    def failed(exc: Exception) -> tuple[str, dict[str, Any]]:
        err = exc if isinstance(exc, AiFailedError) else _fail(db, user, row, started, exc)
        return "error", {"status": err.status, "message": err.message}

    try:
        for event, data in gateway.stream(path, bundle):
            if event in ("start", "delta", "retry", "ping"):
                yield event, data
            elif event == "result":
                try:
                    obj = (accept_plan(db, user, row, started, data, b) if plan
                           else accept_answer(db, user, row, started, data, b, task))  # fmt: skip
                except AiFailedError as exc:  # sortie rejetée par le Core (déjà tracée)
                    finished = True
                    yield failed(exc)
                    return
                finished = True
                yield "result", obj
                return
            elif event == "error":
                finished = True
                yield failed(gateway.error_for(
                    int(data.get("status", 502)), str(data.get("code", "internal_error")),
                    str(data.get("message", ""))))  # fmt: skip
                return
        raise gateway.AiProtocolError(
            "invalid_response", "Le flux du service IA s'est terminé sans résultat."
        )
    except (gateway.AiUnavailableError, gateway.AiProtocolError) as exc:
        finished = True
        yield failed(exc)
    finally:
        if not finished:  # client parti (fermeture du générateur) : on garde la trace
            _finish(db, user, row, AiRequestStatus.ERROR, started, code="cancelled",
                    message="Flux interrompu avant la fin")  # fmt: skip


def approve_plan(db: Session, user: User, plan: MigrationPlan, note: str | None) -> MigrationPlan:
    """Approbation humaine : seules les étapes validées par le Core sont retenues."""
    if plan.status != PlanStatus.DRAFT:
        raise conflict("Ce plan a déjà été décidé")
    valid = [s for s in plan.steps if s["validation"]["ok"]]
    if not valid:
        raise unprocessable("Aucune étape valide : le plan ne peut pas être approuvé")
    plan.steps = [
        {**s, "approved": bool(s["validation"]["ok"])} for s in plan.steps
    ]  # les étapes rejetées par le validateur restent visibles, jamais approuvées
    plan.status, plan.decided_by, plan.decision_note = PlanStatus.APPROVED, user.id, note
    plan.decided_at = datetime.now(UTC)
    return plan
