"""Tableaux de bord (M14) : indicateurs agrégés par organisation, sections choisies selon le rôle.

Aucune donnée n'est inventée : chaque indicateur est calculé à la demande depuis les tables
du noyau, toujours filtré par `org_id`. L'état « en retard » vient de la règle unique `overdue`.
"""

import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.engines.quantum.temporal_engine.overdue import effective_status
from app.models import (
    Asset,
    AuditFinding,
    AuditMission,
    LedgerBlock,
    LedgerEntry,
    QuantumAssessment,
    Remediation,
    Risk,
    TechnicalFinding,
)
from app.models.threat import FindingStatus
from app.services import compliance
from app.services.threat import on_active_asset

ROLES = ("admin", "rssi", "analyst", "auditor", "executive")

# Sections visibles par rôle : la matrice de permissions reste la seule source d'autorisation
# des actions ; ici on ne filtre que la *présentation*.
SECTIONS: dict[str, tuple[str, ...]] = {
    "admin": ("inventory", "findings", "quantum", "risks", "remediations", "ledger"),
    "rssi": (
        "inventory",
        "findings",
        "quantum",
        "risks",
        "remediations",
        "compliance",
        "ledger",
    ),
    "analyst": ("inventory", "findings", "quantum", "remediations"),
    "auditor": ("compliance", "audits", "remediations", "ledger"),
    "executive": ("inventory", "quantum", "risks", "compliance", "remediations"),
}


def _count(db: Session, stmt: Any) -> int:
    return int(db.scalar(stmt) or 0)


def inventory(db: Session, org: uuid.UUID) -> dict[str, Any]:
    base = (Asset.org_id == org, Asset.archived.is_(False))
    return {
        "assets": _count(db, select(func.count()).select_from(Asset).where(*base)),
        "internet_exposed": _count(
            db, select(func.count()).select_from(Asset).where(*base, Asset.internet_exposed)
        ),
        "critical_assets": _count(
            db, select(func.count()).select_from(Asset).where(*base, Asset.criticality >= 4)
        ),
    }


def findings(db: Session, org: uuid.UUID) -> dict[str, Any]:
    rows = db.execute(
        select(
            TechnicalFinding.priority_band, TechnicalFinding.in_kev, TechnicalFinding.status
        ).where(TechnicalFinding.org_id == org, on_active_asset())
    ).all()
    open_rows = [r for r in rows if r.status == FindingStatus.OPEN]
    bands = Counter(str(r.priority_band) for r in open_rows)
    return {
        "open": len(open_rows),
        "open_kev": sum(1 for r in open_rows if r.in_kev),
        "by_band": dict(sorted(bands.items())),
        "remediated": sum(1 for r in rows if r.status == FindingStatus.REMEDIATED),
    }


def quantum(db: Session, org: uuid.UUID) -> dict[str, Any]:
    rows = list(db.scalars(select(QuantumAssessment).where(QuantumAssessment.org_id == org)))
    vulnerable = [a for a in rows if a.vulnerable]
    worst = max(vulnerable, key=lambda a: a.priority_score, default=None)
    return {
        "assessed_assets": len(rows),
        "vulnerable_assets": len(vulnerable),
        "late_assets": sum(1 for a in vulnerable if a.late),
        "states": dict(Counter(a.state for a in rows)),
        "top_priority": None
        if worst is None
        else {
            "asset_id": worst.asset_id,
            "p_exposure": worst.p_exposure,
            "deadline_date": worst.deadline_date,
            "late": worst.late,
            "priority_score": worst.priority_score,
        },
    }


def risks(db: Session, org: uuid.UUID) -> dict[str, Any]:
    rows = list(db.scalars(select(Risk).where(Risk.org_id == org)))
    open_rows = [r for r in rows if r.status.value in ("open", "treated")]
    return {
        "total": len(rows),
        "open": len(open_rows),
        "to_decide": sum(1 for r in rows if r.status.value == "open"),
        "accepted": sum(1 for r in rows if r.status.value == "accepted"),
        "by_band": dict(Counter(r.band for r in open_rows)),
        "max_level": max((r.level for r in open_rows), default=0),
    }


def remediations(db: Session, org: uuid.UUID) -> dict[str, Any]:
    rows = list(db.scalars(select(Remediation).where(Remediation.org_id == org)))
    states = Counter(effective_status(r.due_date, r.status.value) for r in rows)
    return {
        "total": len(rows),
        "by_status": dict(states),
        "overdue": states.get("overdue", 0),
        "awaiting_validation": states.get("awaiting_validation", 0),
    }


def audits(db: Session, org: uuid.UUID) -> dict[str, Any]:
    missions = Counter(
        m.status.value for m in db.scalars(select(AuditMission).where(AuditMission.org_id == org))
    )
    open_findings = _count(
        db,
        select(func.count())
        .select_from(AuditFinding)
        .where(AuditFinding.org_id == org, AuditFinding.status == "open"),
    )
    return {"missions": dict(missions), "open_findings": open_findings}


def ledger(db: Session, org: uuid.UUID) -> dict[str, Any]:
    last = db.scalar(select(func.max(LedgerBlock.created_at)).where(LedgerBlock.org_id == org))
    return {
        "blocks": _count(
            db, select(func.count()).select_from(LedgerBlock).where(LedgerBlock.org_id == org)
        ),
        "pending_entries": _count(
            db,
            select(func.count())
            .select_from(LedgerEntry)
            .where(LedgerEntry.org_id == org, LedgerEntry.block_id.is_(None)),
        ),
        "last_sealed_at": last,
    }


def _compliance(db: Session, org: uuid.UUID) -> dict[str, Any]:
    return {
        "frameworks": [
            {k: s[k] for k in ("code", "name", "applicable", "compliance_rate", "coverage_rate")}
            for s in compliance.summary(db, org)
        ]
    }


_BUILDERS = {
    "inventory": inventory,
    "findings": findings,
    "quantum": quantum,
    "risks": risks,
    "remediations": remediations,
    "audits": audits,
    "ledger": ledger,
    "compliance": _compliance,
}


def build(db: Session, org: uuid.UUID, role: str) -> dict[str, Any]:
    return {
        "role": role,
        "generated_at": datetime.now(UTC),
        "sections": {name: _BUILDERS[name](db, org) for name in SECTIONS[role]},
    }


def report(db: Session, org: uuid.UUID) -> dict[str, Any]:
    """Rapport de synthèse complet (toutes sections), base d'un export PDF ultérieur."""
    return {
        "generated_at": datetime.now(UTC),
        "sections": {name: fn(db, org) for name, fn in _BUILDERS.items()},
    }
