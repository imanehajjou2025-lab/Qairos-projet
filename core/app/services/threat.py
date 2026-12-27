"""Q-THREAT : rapproche logiciels et CVE, calcule applicabilité et priorité, garde les décisions."""

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import Session

from app.engines.threat import Verdict, evaluate, prioritize
from app.engines.threat.applicability import normalize_product
from app.models import (
    Applicability,
    Asset,
    CveRecord,
    EpssScore,
    FindingStatus,
    KevEntry,
    MatchType,
    Observation,
    ObservationMatch,
    ObservationStatus,
    ObservationType,
    TechnicalFinding,
)


def on_active_asset() -> ColumnElement[bool]:
    """Sans actif, ou sur un actif non archivé : les archivés sortent des listes et compteurs."""
    return or_(
        TechnicalFinding.asset_id.is_(None),
        TechnicalFinding.asset_id.not_in(select(Asset.id).where(Asset.archived.is_(True))),
    )


def _asset_by_observation(db: Session, org_id: uuid.UUID) -> dict[uuid.UUID, uuid.UUID]:
    rows = db.execute(
        select(ObservationMatch.observation_id, ObservationMatch.asset_id)
        .join(Asset, Asset.id == ObservationMatch.asset_id)
        .where(
            ObservationMatch.org_id == org_id,
            ObservationMatch.match_type == MatchType.CONFIRMED,
            Asset.archived.is_(False),
        )
    )
    return dict(rows.all())


def _cve_ids(info: dict[str, Any], identifier: str) -> list[str]:
    ids = list(info.get("cves") or [])
    if info.get("cve"):
        ids.append(info["cve"])
    if identifier.upper().startswith("CVE-"):
        ids.append(identifier.split(":")[0])
    return sorted({i.upper() for i in ids if i})


def evaluate_org(db: Session, org_id: uuid.UUID) -> dict[str, int]:
    """Recalcule les constats de l'organisation. Idempotent ; ne touche jamais aux décisions
    humaines (vérification, faux positif, acceptation)."""
    cves = {r.cve_id: r for r in db.scalars(select(CveRecord))}
    by_product: dict[str, list[CveRecord]] = defaultdict(list)
    for rec in cves.values():
        for prod in {normalize_product(e.get("product")) for e in rec.affected}:
            by_product[prod].append(rec)
    kev = {k.cve_id for k in db.scalars(select(KevEntry))}
    epss = {e.cve_id: e.score for e in db.scalars(select(EpssScore))}
    assets = {a.id: a for a in db.scalars(select(Asset).where(Asset.org_id == org_id))}
    matched = _asset_by_observation(db, org_id)
    now = datetime.now(UTC)

    # (asset|cible, cve, produit) -> données agrégées
    work: dict[tuple, dict[str, Any]] = {}

    def add(obs: Observation, cve_id: str, product: str, version: str | None, evidence: str | None):
        rec = cves.get(cve_id)
        asset_id = matched.get(obs.id)
        affected = rec.affected if rec else []
        # Un scanner qui a lu les paquets installés fait foi : NVD nomme le produit (« openssh »)
        # autrement que le paquet (« openssh-server ») et ignore les correctifs de la distribution.
        trusted = evidence in ("package-manager", "authenticated")
        if trusted and obs.type == ObservationType.VULNERABILITY:
            verdict = Verdict("applicable", "Confirmé par le gestionnaire de paquets")
        elif affected and (product or version):
            verdict = evaluate(product, version, evidence, affected)
        else:
            verdict = Verdict("uncertain", "Signalé par un outil, versions non vérifiables")
        key = (asset_id or obs.target, cve_id, normalize_product(product))
        slot = work.setdefault(
            key,
            {"asset_id": asset_id, "target": obs.target, "cve": cve_id, "product": product or "",
             "version": version, "verdict": verdict, "sources": set(), "evidence": evidence,
             "seen": obs.last_seen},
        )  # fmt: skip
        slot["sources"].add(obs.source_tool)
        # Le verdict le plus affirmatif l'emporte (une preuve fiable règle une incertitude).
        order = {"applicable": 3, "uncertain": 2, "not_applicable": 1}
        if order[verdict.applicability] > order[slot["verdict"].applicability]:
            slot["verdict"], slot["evidence"] = verdict, evidence
        slot["seen"] = max(slot["seen"], obs.last_seen)

    open_obs = select(Observation).where(
        Observation.org_id == org_id, Observation.status == ObservationStatus.OPEN
    )
    for obs in db.scalars(open_obs):
        info = obs.normalized or {}
        if obs.type == ObservationType.SOFTWARE:
            product = info.get("product") or obs.identifier
            for rec in by_product.get(normalize_product(product), []):
                add(obs, rec.cve_id, product, info.get("version"), info.get("evidence"))
        elif obs.type == ObservationType.VULNERABILITY:
            for cve_id in _cve_ids(info, obs.identifier):
                add(
                    obs, cve_id, info.get("product") or "",
                    info.get("installed_version") or info.get("version"), info.get("evidence"),
                )  # fmt: skip

    created = updated = 0
    existing = {
        (f.asset_id or f.target, f.cve_id, normalize_product(f.product)): f
        for f in db.scalars(select(TechnicalFinding).where(TechnicalFinding.org_id == org_id))
    }
    for key, w in work.items():
        rec = cves.get(w["cve"])
        asset = assets.get(w["asset_id"]) if w["asset_id"] else None
        pr = prioritize(
            cvss=rec.cvss_score if rec else None,
            epss=epss.get(w["cve"]),
            in_kev=w["cve"] in kev,
            asset_criticality=asset.criticality if asset else None,
            internet_exposed=bool(asset and asset.internet_exposed),
            applicability=w["verdict"].applicability,
        )
        finding = existing.get(key)
        if finding is None:
            finding = TechnicalFinding(
                org_id=org_id, asset_id=w["asset_id"], target=w["target"], cve_id=w["cve"],
                product=w["product"], first_seen=now,
            )  # fmt: skip
            db.add(finding)
            created += 1
        else:
            updated += 1
        finding.version = w["version"]
        finding.applicability = Applicability(w["verdict"].applicability)
        finding.reason = w["verdict"].reason
        finding.sources = sorted(w["sources"])
        finding.evidence_level = w["evidence"]
        finding.cvss_score = rec.cvss_score if rec else None
        finding.in_kev = w["cve"] in kev
        finding.epss = epss.get(w["cve"])
        finding.priority_score = pr.score
        finding.priority_band = pr.band
        finding.priority_explanation = pr.explanation
        finding.last_seen = w["seen"]
    db.flush()
    return {"created": created, "updated": updated, "total": len(work)}


DECIDED_STATUSES = {FindingStatus.FALSE_POSITIVE, FindingStatus.ACCEPTED}
