# ruff: noqa: E501
"""Agents scanners et file de jobs : demande → approbation humaine → bail → rapport → import.

Principes : aucune commande n'est transmise à l'agent, seulement un outil de la liste blanche et des
paramètres à schéma strict ; la cible est contrôlée contre le périmètre à la demande, à l'approbation
et par l'agent lui-même ; le rapport rejoint le même pipeline d'import que le dépôt manuel.
"""

import hashlib
import io
import ipaddress
import json
import secrets
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import bad_request, conflict, forbidden, not_found, unauthorized, unprocessable
from app.models import (
    EvidenceKind,
    EvidenceSource,
    ImportBatch,
    ImportStatus,
    JobStatus,
    ScanJob,
    ScannerAgent,
    Scope,
    Task,
    TaskStatus,
    User,
)
from app.models.scanning import ACTIVE_STATUSES, AgentNonce
from app.services import audit
from app.services import evidence as evidence_svc
from app.services.scope import check_target, normalize_host

TOKEN_PREFIX = "qagt_"  # noqa: S105
PORTS_RE = r"^[0-9]{1,5}([,-][0-9]{1,5}){0,40}$"

# outil de l'agent → (importeur du Core, extension du rapport)
TOOLS: dict[str, tuple[str, str]] = {
    "nmap_scan": ("nmap", "xml"),
    "openvas_scan": ("openvas", "xml"),
    "lynis_audit": ("lynis", "dat"),
    "openscap_scan": ("openscap", "xml"),
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NmapParams(_Strict):
    profile: Literal["discovery", "services", "top-ports"] = "services"
    ports: str | None = Field(default=None, pattern=PORTS_RE)


class OpenvasParams(_Strict):
    config: Literal["full-and-fast"] = "full-and-fast"


class LynisParams(_Strict):
    pass


class OpenscapParams(_Strict):
    profile: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,200}$")
    datastream: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,100}\.xml$")


PARAM_MODELS: dict[str, type[BaseModel]] = {
    "nmap_scan": NmapParams,
    "openvas_scan": OpenvasParams,
    "lynis_audit": LynisParams,
    "openscap_scan": OpenscapParams,
}


def validate_params(tool: str, params: dict[str, Any]) -> dict[str, Any]:
    model = PARAM_MODELS.get(tool)
    if model is None:
        raise unprocessable(f"Outil non autorisé : {tool}")
    try:
        return model.model_validate(params).model_dump(exclude_none=True)
    except ValidationError as exc:
        raise unprocessable(f"Paramètres invalides pour {tool} : {exc.errors()[0]['msg']}") from exc


# --- cible / périmètre -------------------------------------------------------------------------


def _net(value: str) -> ipaddress.IPv4Network | ipaddress.IPv6Network | None:
    try:
        return ipaddress.ip_network(value, strict=False)
    except ValueError:
        return None


def target_allowed(scope: Scope, target: str) -> tuple[bool, str]:
    """Hôte : contrôle du périmètre. Réseau CIDR : tout le réseau doit être couvert par une cible
    du périmètre et aucune exclusion ne doit le recouper."""
    if "/" not in target:
        d = check_target(scope.targets, scope.exclusions, normalize_host(target))
        return d.allowed, d.reason
    net = _net(target)
    if net is None or net.num_addresses > 65536:
        return False, "réseau invalide ou trop large (maximum /16)"
    for ex in scope.exclusions:
        e = _net(ex) if (ex[:1].isdigit() or ":" in ex) else None
        if e is not None and e.version == net.version and (e.overlaps(net)):
            return False, f"le réseau recoupe l'exclusion « {ex} »"
    for entry in scope.targets:
        t = _net(entry) if (entry[:1].isdigit() or ":" in entry) else None
        if t is not None and t.version == net.version and net.subnet_of(t):
            return True, f"couvert par « {entry} »"
    return False, "réseau non couvert par le périmètre"


def manifest_target(target: str) -> str:
    """Le manifeste d'import attend un hôte : on prend l'adresse du réseau (déjà dans le périmètre)."""
    return str(_net(target).network_address) if "/" in target else normalize_host(target)  # type: ignore[union-attr]


# --- agents ------------------------------------------------------------------------------------


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def register_agent(db: Session, user: User, name: str, tools: list[str]) -> tuple[ScannerAgent, str]:
    bad = [t for t in tools if t not in TOOLS]
    if bad or not tools:
        raise unprocessable(f"Outils non autorisés : {', '.join(bad) or '(aucun)'}")
    name = name.strip()
    exists = db.scalar(select(ScannerAgent.id).where(
        ScannerAgent.org_id == user.org_id, ScannerAgent.name == name, ScannerAgent.revoked_at.is_(None)))  # fmt: skip
    if exists:
        raise conflict("Un agent actif porte déjà ce nom")
    token = TOKEN_PREFIX + secrets.token_urlsafe(40)
    agent = ScannerAgent(org_id=user.org_id, name=name, token_hash=_hash(token), token_hint=token[:12],
                         allowed_tools=sorted(set(tools)), created_by=user.id)  # fmt: skip
    db.add(agent)
    db.flush()
    audit.record(db, org_id=user.org_id, user_id=user.id, action="agent.registered",
                 entity_type="scanner_agent", entity_id=agent.id, payload={"name": name, "tools": tools})  # fmt: skip
    return agent, token


def revoke_agent(db: Session, user: User, agent: ScannerAgent) -> None:
    if agent.revoked_at is None:
        agent.revoked_at = datetime.now(UTC)
        # ses jobs en cours repartent dans la file
        for job in db.scalars(select(ScanJob).where(ScanJob.agent_id == agent.id,
                                                    ScanJob.status.in_([s.value for s in ACTIVE_STATUSES]))):  # fmt: skip
            _requeue_or_fail(job, "agent révoqué")
        audit.record(db, org_id=user.org_id, user_id=user.id, action="agent.revoked",
                     entity_type="scanner_agent", entity_id=agent.id, payload={"name": agent.name})  # fmt: skip


def authenticate_agent(db: Session, token: str, timestamp: str | None, nonce: str | None, ip: str | None) -> ScannerAgent:
    """Jeton valide non révoqué + horodatage dans la fenêtre + nonce jamais vu (anti-rejeu)."""
    s = get_settings()
    if not token.startswith(TOKEN_PREFIX):
        raise unauthorized("Jeton d'agent invalide")
    agent = db.scalar(select(ScannerAgent).where(ScannerAgent.token_hash == _hash(token)))
    if agent is None or agent.revoked_at is not None:
        raise unauthorized("Jeton d'agent invalide ou révoqué")
    try:
        ts = int(timestamp or "")
    except ValueError:
        raise unauthorized("En-tête X-Qairos-Timestamp requis") from None
    now = datetime.now(UTC)
    if abs(now.timestamp() - ts) > s.scan_clock_skew_seconds:
        raise unauthorized("Horloge de l'agent hors tolérance (rejeu possible)")
    if not nonce or not (16 <= len(nonce) <= 64):
        raise unauthorized("En-tête X-Qairos-Nonce requis (16 à 64 caractères)")
    try:
        with db.begin_nested():
            db.add(AgentNonce(agent_id=agent.id, org_id=agent.org_id, nonce=nonce, seen_at=now))
            db.flush()
    except IntegrityError:
        raise unauthorized("Nonce déjà utilisé : requête rejouée") from None
    db.execute(delete(AgentNonce).where(AgentNonce.seen_at < now - timedelta(seconds=2 * s.scan_clock_skew_seconds + 60)))
    agent.last_seen_at, agent.last_ip = now, ip
    return agent


# --- jobs côté utilisateur ---------------------------------------------------------------------


def create_job(db: Session, user: User, scope: Scope, tool: str, target: str, params: dict[str, Any]) -> ScanJob:
    if not scope.active:
        raise conflict("Périmètre inactif")
    params = validate_params(tool, params)
    try:
        target_n = target.strip().lower() if "/" in target else normalize_host(target)
    except ValueError as exc:
        raise unprocessable(str(exc)) from exc
    ok, reason = target_allowed(scope, target_n)
    if not ok:
        raise unprocessable(f"Cible hors périmètre : {reason}")
    job = ScanJob(org_id=user.org_id, scope_id=scope.id, tool=tool, target=target_n, params=params,
                  status=JobStatus.PENDING_APPROVAL.value, requested_by=user.id)  # fmt: skip
    db.add(job)
    db.flush()
    audit.record(db, org_id=user.org_id, user_id=user.id, action="scan.requested", entity_type="scan_job",
                 entity_id=job.id, payload={"tool": tool, "target": target_n, "params": params})  # fmt: skip
    return job


def approve_job(db: Session, user: User, job: ScanJob, scope: Scope | None) -> None:
    if job.status != JobStatus.PENDING_APPROVAL.value:
        raise conflict("Ce scan n'est pas en attente d'approbation")
    if job.requested_by == user.id:
        raise forbidden()  # séparation des tâches : l'approbateur n'est pas le demandeur
    if scope is None or not scope.active:
        raise conflict("Périmètre supprimé ou inactif")
    ok, reason = target_allowed(scope, job.target)  # le périmètre a pu changer depuis la demande
    if not ok:
        raise unprocessable(f"Cible désormais hors périmètre : {reason}")
    job.status, job.approved_by, job.approved_at = JobStatus.APPROVED.value, user.id, datetime.now(UTC)
    audit.record(db, org_id=user.org_id, user_id=user.id, action="scan.approved", entity_type="scan_job", entity_id=job.id)  # fmt: skip


def reject_job(db: Session, user: User, job: ScanJob) -> None:
    if job.status != JobStatus.PENDING_APPROVAL.value:
        raise conflict("Ce scan n'est pas en attente d'approbation")
    job.status, job.finished_at = JobStatus.REJECTED.value, datetime.now(UTC)
    audit.record(db, org_id=user.org_id, user_id=user.id, action="scan.rejected", entity_type="scan_job", entity_id=job.id)  # fmt: skip


def cancel_job(db: Session, user: User, job: ScanJob) -> None:
    if job.status in (JobStatus.DONE.value, JobStatus.FAILED.value, JobStatus.REJECTED.value,
                      JobStatus.CANCELLED.value, JobStatus.UPLOADED.value):  # fmt: skip
        raise conflict("Ce scan est terminé")
    job.status, job.finished_at = JobStatus.CANCELLED.value, datetime.now(UTC)
    audit.record(db, org_id=user.org_id, user_id=user.id, action="scan.cancelled", entity_type="scan_job", entity_id=job.id)  # fmt: skip


def refresh(db: Session, job: ScanJob) -> ScanJob:
    """Un job « uploaded » devient « done » / « failed » selon le résultat de l'import."""
    if job.status == JobStatus.UPLOADED.value and job.import_id:
        batch = db.get(ImportBatch, job.import_id)
        if batch and batch.status in (ImportStatus.SUCCESS, ImportStatus.FAILED, ImportStatus.PARTIAL):
            ok = batch.status != ImportStatus.FAILED and batch.files_ok > 0
            job.status = JobStatus.DONE.value if ok else JobStatus.FAILED.value
            job.error = None if ok else (batch.error or "import du rapport sans résultat exploitable")
            job.finished_at = datetime.now(UTC)
    return job


# --- jobs côté agent ---------------------------------------------------------------------------


def _requeue_or_fail(job: ScanJob, reason: str) -> None:
    if job.attempts < get_settings().scan_max_attempts:
        job.status, job.agent_id, job.lease_expires_at = JobStatus.APPROVED.value, None, None
        job.error = f"reprise après : {reason}"
    else:
        job.status, job.finished_at, job.error = JobStatus.FAILED.value, datetime.now(UTC), f"abandon : {reason}"


def requeue_expired(db: Session, org_id: uuid.UUID) -> int:
    now = datetime.now(UTC)
    rows = db.scalars(select(ScanJob).where(
        ScanJob.org_id == org_id, ScanJob.status.in_([s.value for s in ACTIVE_STATUSES]),
        ScanJob.lease_expires_at < now).with_for_update(skip_locked=True))  # fmt: skip
    n = 0
    for job in rows:
        _requeue_or_fail(job, "bail expiré (agent injoignable)")
        n += 1
    return n


def claim(db: Session, agent: ScannerAgent) -> ScanJob | None:
    requeue_expired(db, agent.org_id)
    db.flush()  # autoflush désactivé : rendre visibles les jobs remis dans la file
    job = db.scalar(select(ScanJob).where(
        ScanJob.org_id == agent.org_id, ScanJob.status == JobStatus.APPROVED.value,
        ScanJob.tool.in_(agent.allowed_tools)).order_by(ScanJob.created_at).limit(1)
        .with_for_update(skip_locked=True))  # fmt: skip
    if job is None:
        return None
    scope = db.get(Scope, job.scope_id)
    if scope is None or not scope.active or not target_allowed(scope, job.target)[0]:
        job.status, job.finished_at, job.error = JobStatus.FAILED.value, datetime.now(UTC), "cible plus autorisée par le périmètre"
        return None
    now = datetime.now(UTC)
    job.status, job.agent_id, job.claimed_at = JobStatus.CLAIMED.value, agent.id, now
    job.lease_expires_at = now + timedelta(seconds=get_settings().scan_lease_seconds)
    job.attempts += 1
    audit.record(db, org_id=agent.org_id, action="scan.claimed", entity_type="scan_job", entity_id=job.id,
                 payload={"agent": agent.name, "attempt": job.attempts})  # fmt: skip
    return job


def own_job(db: Session, agent: ScannerAgent, job_id: uuid.UUID) -> ScanJob:
    job = db.get(ScanJob, job_id)
    if job is None or job.org_id != agent.org_id or job.agent_id != agent.id:
        raise not_found()
    return job


def heartbeat(db: Session, agent: ScannerAgent, job: ScanJob) -> bool:
    """Prolonge le bail. Retourne False si le job a été annulé (l'agent doit tuer le scan)."""
    if job.status == JobStatus.CANCELLED.value:
        return False
    if job.status not in (JobStatus.CLAIMED.value, JobStatus.RUNNING.value):
        raise conflict("Ce job n'est plus actif pour cet agent")
    job.status = JobStatus.RUNNING.value
    job.lease_expires_at = datetime.now(UTC) + timedelta(seconds=get_settings().scan_lease_seconds)
    return True


def fail(db: Session, agent: ScannerAgent, job: ScanJob, error: str, retryable: bool) -> None:
    if job.status not in (JobStatus.CLAIMED.value, JobStatus.RUNNING.value):
        raise conflict("Ce job n'est plus actif pour cet agent")
    audit.record(db, org_id=agent.org_id, action="scan.agent_failed", entity_type="scan_job", entity_id=job.id,
                 payload={"agent": agent.name, "error": error[:300], "retryable": retryable})  # fmt: skip
    if retryable:
        _requeue_or_fail(job, error[:200])
    else:
        job.status, job.finished_at, job.error = JobStatus.FAILED.value, datetime.now(UTC), error[:500]


def receive_report(db: Session, agent: ScannerAgent, job: ScanJob, data: bytes, sha256: str, tool_version: str) -> ImportBatch:
    s = get_settings()
    if job.status not in (JobStatus.CLAIMED.value, JobStatus.RUNNING.value):
        raise conflict("Ce job n'est plus actif pour cet agent (rapport déjà reçu, annulé ou expiré)")
    if len(data) == 0:
        raise bad_request("Rapport vide")
    if len(data) > s.scan_report_max_mb * 2**20:
        raise bad_request(f"Rapport trop volumineux (maximum {s.scan_report_max_mb} Mo)")
    actual = hashlib.sha256(data).hexdigest()
    if actual != sha256.lower():
        raise bad_request("Empreinte SHA-256 du rapport différente de celle annoncée")
    scope = db.get(Scope, job.scope_id)
    user = db.get(User, job.requested_by) if job.requested_by else None
    if scope is None or user is None:
        raise conflict("Contexte du job incomplet (périmètre ou demandeur supprimé)")
    importer, ext = TOOLS[job.tool]
    path = f"{importer}/{job.id}.{ext}"
    manifest = {
        "schema_version": "0.1",
        "campaign": {"kind": "periodic", "label": f"agent:{agent.name}"[:200]},
        "collected_at": datetime.now(UTC).isoformat(),
        "collected_by": f"agent:{agent.name}"[:200],
        "files": [{
            "path": path, "tool": importer, "tool_version": tool_version[:50] or None,
            "target": manifest_target(job.target),
            "command": f"{job.tool} {job.target} {json.dumps(job.params, sort_keys=True)}"[:1000],
            "sha256": actual,
        }],
    }  # fmt: skip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest))
        z.writestr(path, data)
    buf.seek(0)
    package = evidence_svc.create_evidence(
        db, user, user.org_id, buf, filename=f"agent-{job.id}.zip", mime="application/zip",
        title=f"Paquet agent {agent.name} — {job.tool} {job.target}", kind=EvidenceKind.PACKAGE,
        source=EvidenceSource.IMPORT, max_bytes=s.max_package_mb * 2**20)  # fmt: skip
    task = Task(org_id=user.org_id, kind="import_package", status=TaskStatus.PENDING, created_by=user.id,
                params={"scope_id": str(scope.id), "evidence_id": str(package.id), "scan_job": str(job.id)})  # fmt: skip
    db.add(task)
    db.flush()
    batch = ImportBatch(org_id=user.org_id, created_by=user.id, tool=importer, scope_id=scope.id,
                        package_evidence_id=package.id, task_id=task.id)  # fmt: skip
    db.add(batch)
    db.flush()
    task.params = {**task.params, "import_id": str(batch.id)}
    job.status, job.import_id, job.tool_version = JobStatus.UPLOADED.value, batch.id, tool_version[:100]
    job.report_sha256, job.report_bytes, job.lease_expires_at = actual, len(data), None
    audit.record(db, org_id=agent.org_id, action="scan.report_received", entity_type="scan_job", entity_id=job.id,
                 payload={"agent": agent.name, "sha256": actual, "bytes": len(data), "tool_version": tool_version[:100]})  # fmt: skip
    return batch

