"""Construction du *context bundle* envoyé à l'IA (contracts/ai-service.md § 3).

Principes : seules les données de l'organisation de l'appelant ; minimum nécessaire ; les textes
libres (descriptions, motifs) sont placés sous `untrusted` et tronqués : ce sont des **données**,
jamais des instructions. Les résultats de moteurs (`engine_results`) sont des faits calculés par le
Core que l'IA explique sans les recalculer.
"""

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deps import get_in_org
from app.errors import unprocessable
from app.models import (
    Asset,
    BusinessService,
    CryptoAsset,
    QuantumAssessment,
    Risk,
    TechnicalFinding,
)
from app.models.threat import FindingStatus
from app.services.propagation import asset_x_years

SUPPORTED = ("asset", "service", "technical_finding", "risk", "quantum_assessment", "crypto_asset")
MAX_UNTRUSTED = 500


def _untrusted(**fields: str | None) -> dict[str, str]:
    return {k: v[:MAX_UNTRUSTED] for k, v in fields.items() if v}


class Bundle:
    """Entités et résultats de moteurs, dédupliqués ; garde la liste des références autorisées."""

    def __init__(self) -> None:
        self.entities: list[dict[str, Any]] = []
        self.engine_results: list[dict[str, Any]] = []
        self._seen: set[tuple[str, str]] = set()

    def add(self, type_: str, id_: uuid.UUID, data: dict[str, Any]) -> None:
        key = (type_, str(id_))
        if key not in self._seen:
            self._seen.add(key)
            self.entities.append({"type": type_, "id": str(id_), "data": data})

    def result(self, name: str, entity: tuple[str, uuid.UUID], value: Any, factors: dict) -> None:
        self.engine_results.append(
            {
                "name": name,
                "entity": {"type": entity[0], "id": str(entity[1])},
                "value": value,
                "factors": factors,
            }
        )

    @property
    def refs(self) -> set[tuple[str, str]]:
        return set(self._seen)

    def build(self, **head: Any) -> dict[str, Any]:
        context = {
            "entities": self.entities,
            "engine_results": self.engine_results,
            "documents": [],
        }
        return {**head, "context": context}


def fingerprint(bundle: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(bundle, sort_keys=True, default=str).encode()).hexdigest()


def check_size(bundle: dict[str, Any], limit: int) -> None:
    if len(json.dumps(bundle, default=str)) > limit:
        raise unprocessable("Contexte trop volumineux pour l'IA : réduisez la sélection.")


# --- Entités -----------------------------------------------------------------------------


def add_asset(db: Session, org: uuid.UUID, b: Bundle, asset: Asset, deep: bool = True) -> None:
    x = asset_x_years(db, org).get(asset.id)
    b.add("asset", asset.id, {
        "name": asset.name, "type": asset.type.value, "criticality": asset.criticality,
        "dgssi_level": asset.dgssi_level, "internet_exposed": asset.internet_exposed,
        "x_years": x,
    })  # fmt: skip
    if not deep:
        return
    for c in db.scalars(
        select(CryptoAsset)
        .where(CryptoAsset.org_id == org, CryptoAsset.asset_id == asset.id,
               CryptoAsset.retired_at.is_(None))
        .limit(20)
    ):  # fmt: skip
        add_crypto(b, c)
    qa = db.scalar(select(QuantumAssessment).where(QuantumAssessment.asset_id == asset.id))
    if qa is not None:
        add_quantum(b, qa)
    for f in db.scalars(
        select(TechnicalFinding)
        .where(TechnicalFinding.org_id == org, TechnicalFinding.asset_id == asset.id,
               TechnicalFinding.status == FindingStatus.OPEN)
        .order_by(TechnicalFinding.priority_score.desc())
        .limit(10)
    ):  # fmt: skip
        add_finding(b, f)


def add_crypto(b: Bundle, c: CryptoAsset) -> None:
    b.add("crypto_asset", c.id, {
        "asset_id": str(c.asset_id) if c.asset_id else None, "protocol": c.protocol,
        "algorithm": c.algorithm, "key_size": c.key_size, "port": c.port,
        "quantum_vulnerable": c.quantum_vulnerable, "pqc_status": c.pqc_status.value,
        "classical_weakness": c.classical_weakness,
    })  # fmt: skip


def add_quantum(b: Bundle, q: QuantumAssessment) -> None:
    b.add("quantum_assessment", q.id, {
        "asset_id": str(q.asset_id), "vulnerable": q.vulnerable, "x_years": q.x_years,
        "y_years": q.y_years, "p_exposure": q.p_exposure,
        "deadline_date": q.deadline_date.isoformat() if q.deadline_date else None,
        "late": q.late, "state": q.state,
    })  # fmt: skip
    b.result("quantum_priority_score", ("quantum_assessment", q.id), q.priority_score,
             {"p_exposure": q.p_exposure, "parameters_version": q.parameters_version})  # fmt: skip


def add_finding(b: Bundle, f: TechnicalFinding) -> None:
    b.add("technical_finding", f.id, {
        "asset_id": str(f.asset_id) if f.asset_id else None, "cve_id": f.cve_id,
        "product": f.product, "version": f.version, "applicability": f.applicability.value,
        "verification": f.verification.value, "status": f.status.value, "in_kev": f.in_kev,
        "epss": f.epss, "cvss": f.cvss_score, "priority_band": f.priority_band,
        "untrusted": _untrusted(reason=f.reason, note=f.decision_note),
    })  # fmt: skip
    b.result("priority_score", ("technical_finding", f.id), f.priority_score,
             {"band": f.priority_band, "in_kev": f.in_kev, "epss": f.epss})  # fmt: skip


def add_risk(b: Bundle, r: Risk) -> None:
    b.add("risk", r.id, {
        "likelihood": r.likelihood, "impact": r.impact, "level": r.level, "band": r.band,
        "status": r.status.value, "treatment": r.treatment.value if r.treatment else None,
        "untrusted": _untrusted(title=r.title, description=r.description),
    })  # fmt: skip


def add_service(db: Session, org: uuid.UUID, b: Bundle, svc: BusinessService) -> None:
    b.add("service", svc.id, {
        "dgssi_level": svc.dgssi_level, "confidentiality_years": svc.confidentiality_years,
        "untrusted": _untrusted(name=svc.name, description=svc.description),
    })  # fmt: skip


def add_entity(db: Session, org: uuid.UUID, b: Bundle, type_: str, id_: uuid.UUID) -> None:
    """Ajoute une entité demandée ; 404 si elle n'appartient pas à l'organisation de l'appelant."""
    if type_ not in SUPPORTED:
        raise unprocessable(f"Type d'objet non pris en charge par l'IA : {type_}")
    if type_ == "asset":
        add_asset(db, org, b, get_in_org(db, Asset, id_, org))
    elif type_ == "technical_finding":
        f = get_in_org(db, TechnicalFinding, id_, org)
        add_finding(b, f)
        if f.asset_id:
            add_asset(db, org, b, get_in_org(db, Asset, f.asset_id, org), deep=False)
    elif type_ == "risk":
        add_risk(b, get_in_org(db, Risk, id_, org))
    elif type_ == "service":
        add_service(db, org, b, get_in_org(db, BusinessService, id_, org))
    elif type_ == "quantum_assessment":
        q = get_in_org(db, QuantumAssessment, id_, org)
        add_quantum(b, q)
        add_asset(db, org, b, get_in_org(db, Asset, q.asset_id, org), deep=False)
    elif type_ == "crypto_asset":
        c = get_in_org(db, CryptoAsset, id_, org)
        add_crypto(b, c)
        if c.asset_id:
            add_asset(db, org, b, get_in_org(db, Asset, c.asset_id, org), deep=False)


def migration_context(
    db: Session, org: uuid.UUID, b: Bundle, asset_ids: list[uuid.UUID] | None
) -> None:
    """Actifs vulnérables au quantique (les plus urgents d'abord), avec leur cryptographie."""
    vulnerable = set(
        db.scalars(
            select(CryptoAsset.asset_id).where(
                CryptoAsset.org_id == org, CryptoAsset.quantum_vulnerable.is_(True),
                CryptoAsset.retired_at.is_(None), CryptoAsset.asset_id.is_not(None),
            )
        )
    )  # fmt: skip
    stmt = select(Asset).where(Asset.org_id == org, Asset.id.in_(vulnerable))
    if asset_ids:
        stmt = stmt.where(Asset.id.in_(asset_ids))
    for asset in db.scalars(stmt.order_by(Asset.criticality.desc(), Asset.name).limit(20)):
        add_asset(db, org, b, asset)
