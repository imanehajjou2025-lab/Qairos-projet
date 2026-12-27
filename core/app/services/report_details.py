# ruff: noqa: E501
"""Détail du rapport de synthèse : listes lues en base, toujours filtrées par organisation.
La vérification du registre n'est lancée que pour un utilisateur autorisé à la demander."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engines.quantum.temporal_engine.overdue import effective_status
from app.models import (
    Asset,
    CryptoAsset,
    LedgerBlock,
    QuantumAssessment,
    QuantumParameters,
    Remediation,
    Risk,
    TechnicalFinding,
    User,
)
from app.models.threat import FindingStatus
from app.services import ledger, rbac
from app.services.threat import on_active_asset

LIMIT = 10


def collect(db: Session, user: User) -> dict[str, Any]:
    org = user.org_id
    names: dict[uuid.UUID, str] = dict(
        db.execute(select(Asset.id, Asset.name).where(Asset.org_id == org)).tuples().all()
    )
    archived = set(db.scalars(select(Asset.id).where(Asset.org_id == org, Asset.archived)))

    risks = [
        {"title": r.title, "level": r.level, "band": r.band, "status": r.status.value,
         "residual": r.residual_level}
        for r in db.scalars(
            select(Risk).where(Risk.org_id == org).order_by(Risk.level.desc(), Risk.title)
        )
        if r.status.value in ("open", "treated")
    ][:LIMIT]  # fmt: skip

    quantum = [
        {"asset": names.get(a.asset_id, "—"), "vulnerable": a.vulnerable, "p": a.p_exposure,
         "deadline": a.deadline_date, "late": a.late, "x": a.x_years}
        for a in db.scalars(
            select(QuantumAssessment)
            .where(QuantumAssessment.org_id == org)
            .order_by(QuantumAssessment.priority_score.desc())
        )
        if a.asset_id not in archived
    ][:LIMIT]  # fmt: skip

    algorithms: dict[tuple[str, str, str], int] = {}
    for c in db.scalars(
        select(CryptoAsset).where(CryptoAsset.org_id == org, CryptoAsset.retired_at.is_(None))
    ):
        if c.asset_id not in archived:
            key = (c.algorithm, c.protocol, c.pqc_status.value)
            algorithms[key] = algorithms.get(key, 0) + 1
    order = {"vulnerable": 0, "hybrid": 1, "pqc": 2, "not_applicable": 3}
    crypto = [
        {"algorithm": a, "protocol": p, "status": s, "count": n}
        for (a, p, s), n in sorted(algorithms.items(), key=lambda i: (order.get(i[0][2], 9), i[0]))
    ]

    findings = [
        {"cve": f.cve_id, "asset": names.get(f.asset_id, "—") if f.asset_id else f.target or "—",
         "product": f.product, "band": f.priority_band, "kev": f.in_kev, "cvss": f.cvss_score}
        for f in db.scalars(
            select(TechnicalFinding)
            .where(TechnicalFinding.org_id == org, TechnicalFinding.status == FindingStatus.OPEN,
                   on_active_asset())
            .order_by(TechnicalFinding.priority_score.desc(), TechnicalFinding.cve_id)
            .limit(LIMIT)
        )
    ]  # fmt: skip

    remediations = [
        {"title": r.title, "status": effective_status(r.due_date, r.status.value), "due": r.due_date}
        for r in db.scalars(
            select(Remediation).where(Remediation.org_id == org).order_by(Remediation.due_date)
        )
    ][:LIMIT]

    params = db.scalar(
        select(QuantumParameters).where(QuantumParameters.org_id == org, QuantumParameters.active)
    )
    integrity = None
    if "ledger.verify" in rbac.effective_permissions(db, user):
        result = ledger.verify(db, org)
        head = db.scalar(
            select(LedgerBlock.block_hash)
            .where(LedgerBlock.org_id == org)
            .order_by(LedgerBlock.index.desc())
            .limit(1)
        )
        integrity = {**result, "head": head}

    return {
        "risks": risks,
        "quantum": quantum,
        "crypto": crypto,
        "findings": findings,
        "remediations": remediations,
        "parameters": None
        if params is None
        else {"z_cdf": params.z_cdf, "threshold": params.threshold, "runs": params.runs,
              "seed": params.seed, "version": params.version},
        "integrity": integrity,
    }  # fmt: skip
