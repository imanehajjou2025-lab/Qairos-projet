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
    AuditFinding,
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


# Cible proposée au modèle selon l'usage remplacé (le validateur reste seul juge).
_REPLACEMENT = {
    "signature": "ML-DSA-65",
    "key_exchange": "X25519MLKEM768",
    "encryption": "ML-KEM-768",
}


def add_crypto(b: Bundle, c: CryptoAsset, replace_with: str | None = None) -> None:
    b.add("crypto_asset", c.id, {
        **({"replace_with": replace_with} if replace_with else {}),
        "asset_id": str(c.asset_id) if c.asset_id else None, "protocol": c.protocol,
        "algorithm": c.algorithm, "usage": str(c.usage), "key_size": c.key_size, "port": c.port,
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


def compliance_context(
    db: Session, org: uuid.UUID, b: Bundle, framework_id: uuid.UUID | None
) -> None:
    """Écarts de conformité : taux et exigences à traiter, calculés par le moteur de conformité."""
    from app.services import compliance  # import tardif : évite un cycle de modules

    summaries = compliance.summary(db, org, framework_id)
    if not summaries:
        raise unprocessable("Aucun référentiel à analyser")
    for s in summaries:
        b.engine_results.append({
            "name": "compliance_summary", "entity": None, "value": s["compliance_rate"],
            "factors": {k: s[k] for k in ("code", "name", "version", "applicable", "counts",
                                          "coverage_rate", "unverified_sources")},
        })  # fmt: skip
        for gap in compliance.gaps(db, org, s["framework_id"])[:25]:
            b.add("requirement", gap["requirement_id"], {
                "framework": s["code"], "ref": gap["ref"], "type": gap["type"],
                "state": gap["state"], "controls_linked": len(gap["controls"]),
                "untrusted": _untrusted(title=gap["title"]),
            })  # fmt: skip


def risks_context(db: Session, org: uuid.UUID, b: Bundle) -> None:
    """Registre des risques ouverts (les plus élevés d'abord) et indicateurs du tableau de bord."""
    from app.services import dashboard  # import tardif : évite un cycle de modules

    rows = [r for r in db.scalars(select(Risk).where(Risk.org_id == org))
            if r.status.value in ("open", "treated")]  # fmt: skip
    for r in sorted(rows, key=lambda r: r.level, reverse=True)[:15]:
        add_risk(b, r)
    b.engine_results.append({"name": "risk_register_summary", "entity": None, "value": None,
                             "factors": dashboard.risks(db, org)})  # fmt: skip


def audit_context(db: Session, org: uuid.UUID, b: Bundle) -> None:
    """Préparation d'audit : missions, constats ouverts, remédiations, conformité (Core)."""
    from app.services import compliance, dashboard  # import tardif : évite un cycle de modules

    b.engine_results.append({"name": "audit_summary", "entity": None, "value": None,
                             "factors": dashboard.audits(db, org)})  # fmt: skip
    b.engine_results.append({"name": "remediation_summary", "entity": None, "value": None,
                             "factors": dashboard.remediations(db, org)})  # fmt: skip
    for s in compliance.summary(db, org):
        b.engine_results.append({
            "name": "compliance_summary", "entity": None, "value": s["compliance_rate"],
            "factors": {k: s[k] for k in ("code", "applicable", "counts", "coverage_rate")},
        })  # fmt: skip
    for f in db.scalars(
        select(AuditFinding).where(AuditFinding.org_id == org, AuditFinding.status == "open")
        .order_by(AuditFinding.created_at.desc()).limit(15)
    ):  # fmt: skip
        b.add("audit_finding", f.id, {"severity": f.severity, "status": f.status,
                                      "untrusted": _untrusted(title=f.title)})  # fmt: skip


def scenarios_context(
    db: Session,
    org: uuid.UUID,
    b: Bundle,
    asset_ids: list[uuid.UUID] | None,
    scenarios: list[dict[str, Any]],
) -> None:
    """Scénarios « et si » Q-CLOCK, calculés par le moteur du Core (le scénario « Référence »
    sert de point de comparaison) ; l'IA les compare sans rien recalculer."""
    from app.services import quantum as quantum_svc  # import tardif : évite un cycle de modules

    wanted = [{"name": "Référence"}] if all(s["name"] != "Référence" for s in scenarios) else []
    out = quantum_svc.what_if(db, org, asset_ids, [*wanted, *scenarios])
    kept = {row["asset_id"] for sc in out["scenarios"] for row in sc["assets"]}
    assets = list(
        db.scalars(
            select(Asset).where(Asset.org_id == org, Asset.id.in_(kept))
            .order_by(Asset.criticality.desc(), Asset.name).limit(20)
        )
    )  # fmt: skip
    for asset in assets:
        add_asset(db, org, b, asset, deep=False)
        if qa := db.scalar(select(QuantumAssessment).where(QuantumAssessment.asset_id == asset.id)):
            add_quantum(b, qa)
    shown = {a.id for a in assets}
    for sc in out["scenarios"]:
        spec = next((s for s in scenarios if s["name"] == sc["name"]), {})
        for row in sc["assets"]:
            if row["asset_id"] not in shown:
                continue
            b.result("quantum_what_if", ("asset", row["asset_id"]), row["p_exposure"], {
                "scenario": sc["name"],
                "assumptions": {k: v for k, v in spec.items() if k != "name"},
                "x_years": row["x_years"], "y_years": row["y_years"],
                "d_star_years": row["d_star_years"], "late": row["late"],
                "parameters_version": out["parameters_version"],
            })  # fmt: skip
    for sc in out["scenarios"]:
        b.engine_results.append({
            "name": "quantum_what_if_summary", "entity": None, "value": sc["mean_p_exposure"],
            "factors": {"scenario": sc["name"], "late_count": sc["late_count"],
                        "assets_evaluated": len(sc["assets"])},
        })  # fmt: skip
    if not kept:
        raise unprocessable("Aucun actif vulnérable au quantique à simuler")


def paths_context(
    db: Session,
    org: uuid.UUID,
    b: Bundle,
    source: uuid.UUID,
    target: uuid.UUID,
    isolate: list[uuid.UUID],
    max_depth: int,
) -> None:
    """Chemins entre deux actifs et impact d'un isolement : faits calculés par le Core."""
    from app.services import exposure  # import tardif : évite un cycle de modules

    names = {a.id: a for a in db.scalars(select(Asset).where(Asset.org_id == org))}
    paths = exposure.find_paths(db, org, source, target, max_depth)
    on_path = list(dict.fromkeys(n for p in paths for n in p)) or [source, target]
    for asset_id in [*on_path, *isolate][:12]:
        if asset_id in names:
            add_asset(db, org, b, names[asset_id], deep=True)
    b.engine_results.append({
        "name": "graph_paths", "entity": None, "value": len(paths),
        "factors": {"source": names[source].name, "target": names[target].name,
                    "paths": [[names[n].name if n in names else str(n) for n in p] for p in paths]},
    })  # fmt: skip
    if isolate:
        impact = exposure.what_if_isolate(db, org, set(isolate))
        b.engine_results.append({
            "name": "graph_isolate", "entity": None, "value": len(impact.get("services", [])),
            "factors": {"isolated": [names[i].name for i in isolate if i in names], **impact},
        })  # fmt: skip


def vulnerable_asset_ids(db: Session, org: uuid.UUID) -> set[uuid.UUID]:
    """Actifs ayant une cryptographie active vulnérable au quantique : même critère pour choisir les
    actifs d'un plan et pour le valider (évalués par Q-CLOCK ou pas encore)."""
    return {
        a
        for a in db.scalars(
            select(CryptoAsset.asset_id).where(
                CryptoAsset.org_id == org, CryptoAsset.quantum_vulnerable.is_(True),
                CryptoAsset.retired_at.is_(None), CryptoAsset.asset_id.is_not(None),
            )
        )
        if a is not None
    }  # fmt: skip


def migration_context(
    db: Session, org: uuid.UUID, b: Bundle, asset_ids: list[uuid.UUID] | None
) -> None:
    """Actifs vulnérables au quantique (les plus critiques d'abord). Contexte réduit au nécessaire
    (évaluation, algorithmes vulnérables distincts) pour tenir dans la fenêtre du modèle."""
    stmt = select(Asset).where(
        Asset.org_id == org, Asset.id.in_(vulnerable_asset_ids(db, org)), Asset.archived.is_(False)
    )
    if asset_ids:
        stmt = stmt.where(Asset.id.in_(asset_ids))
    for asset in db.scalars(stmt.order_by(Asset.criticality.desc(), Asset.name).limit(20)):
        add_asset(db, org, b, asset, deep=False)
        qa = db.scalar(select(QuantumAssessment).where(QuantumAssessment.asset_id == asset.id))
        if qa is not None:
            add_quantum(b, qa)
        seen: set[tuple[str, str]] = set()
        for c in db.scalars(
            select(CryptoAsset)
            .where(
                CryptoAsset.org_id == org, CryptoAsset.asset_id == asset.id,
                CryptoAsset.quantum_vulnerable.is_(True), CryptoAsset.retired_at.is_(None),
            )
            .order_by(CryptoAsset.protocol, CryptoAsset.algorithm)
        ):  # fmt: skip
            if (c.protocol, c.algorithm) not in seen:
                seen.add((c.protocol, c.algorithm))
                add_crypto(b, c, replace_with=_REPLACEMENT.get(str(c.usage)))
