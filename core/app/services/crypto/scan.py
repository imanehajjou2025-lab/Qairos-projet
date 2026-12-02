"""Exécution d'un scan cryptographique (appelée par la tâche Celery)."""

import time
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.connectors import ScanError
from app.connectors.ssh import scan_ssh
from app.connectors.tls import scan_tls
from app.models import Scope, Task, TaskStatus, User
from app.services import audit
from app.services.crypto.inventory import sync_inventory, to_observation
from app.services.crypto.normalize import Finding, ssh_findings, tls_findings
from app.services.ingestion import store_observations
from app.services.scope import check_target

# Points d'appel des scanners (remplacés dans les tests, qui n'ont pas les labs).
SCANNERS = {
    "tls": (lambda host, port: scan_tls(host, port), tls_findings, "sslyze"),
    "ssh": (lambda host, port: scan_ssh(host, port), ssh_findings, "ssh-audit"),
}


def run_crypto_scan(db: Session, task_id: uuid.UUID) -> None:
    task = db.get(Task, task_id)
    if task is None:
        return
    task.status = TaskStatus.RUNNING
    task.started_at = datetime.now(UTC)
    db.commit()

    try:
        result = _scan(db, task)
        task.result = result
        task.status = TaskStatus.SUCCESS
    except Exception as exc:  # noqa: BLE001 - la tâche doit toujours se terminer proprement
        db.rollback()
        task = db.get(Task, task_id)
        if task is None:
            return
        task.status = TaskStatus.FAILURE
        task.error = f"Erreur interne pendant le scan : {type(exc).__name__}"
    task.finished_at = datetime.now(UTC)
    db.commit()


def _scan(db: Session, task: Task) -> dict[str, Any]:
    user = db.get(User, task.created_by) if task.created_by else None
    scope = db.get(Scope, uuid.UUID(task.params["scope_id"]))
    if user is None or scope is None or scope.org_id != task.org_id:
        raise RuntimeError("contexte de scan invalide")

    delay = 1.0 / max(scope.rate_limit, 1)
    report: list[dict[str, Any]] = []
    totals = {"observations_created": 0, "observations_updated": 0}
    inventory = {"created": 0, "updated": 0, "retired": 0}

    for target in task.params["targets"]:
        host, port, protocol = target["host"], int(target["port"]), target["protocol"]
        entry: dict[str, Any] = {"host": host, "port": port, "protocol": protocol}
        # Le périmètre peut avoir changé depuis la demande : on revérifie juste avant.
        decision = check_target(scope.targets, scope.exclusions, host)
        if not scope.active or not decision.allowed:
            entry.update(status="refusé", error="hors périmètre au moment du scan")
            report.append(entry)
            continue
        runner, normalizer, tool = SCANNERS[protocol]
        try:
            raw = runner(host, port)
            findings: list[Finding] = normalizer(raw)
        except ScanError as exc:
            entry.update(status="erreur", error=str(exc))
            report.append(entry)
            continue
        finally:
            time.sleep(delay)  # limite de débit du périmètre

        items = [to_observation(f, host, port, tool, raw_ref=f"task:{task.id}") for f in findings]
        stored = store_observations(db, user, items, scope.id)
        totals["observations_created"] += stored.created
        totals["observations_updated"] += stored.updated
        pairs = [(findings[index], obs) for index, obs, _ in stored.items]
        counts = sync_inventory(db, task.org_id, host, port, protocol, pairs)
        for key in inventory:
            inventory[key] += counts[key]
        entry.update(
            status="ok",
            findings=len(findings),
            quantum_vulnerable=sum(1 for f in findings if f.classification.quantum_vulnerable),
        )
        report.append(entry)
        db.commit()

    audit.record(
        db,
        org_id=task.org_id,
        user_id=user.id,
        action="crypto.scan",
        entity_type="task",
        entity_id=task.id,
        payload={"targets": len(report), "inventory": inventory},
    )
    return {"targets": report, **totals, "inventory": inventory}
