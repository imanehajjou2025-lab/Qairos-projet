# ruff: noqa: E501
"""Rapports (S7) : instantanés avant / après, détection de changements, proposition de criticité,
rendu HTML et PDF. Tout est calculé depuis les tables du noyau, filtré par organisation ; la
proposition de criticité n'est qu'une suggestion : un humain décide (aucune écriture)."""

import html
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import not_found
from app.models import (
    Asset,
    BusinessService,
    CryptoAsset,
    Dependency,
    LedgerBlock,
    Observation,
    Remediation,
    ServiceAsset,
    Snapshot,
    TechnicalFinding,
    User,
)
from app.services import dashboard
from app.services.propagation import asset_x_years

# --- Instantanés -------------------------------------------------------------------------------


def _flatten(prefix: str, value: Any, out: dict[str, float]) -> None:
    if isinstance(value, bool | int | float):
        out[prefix] = float(value)
    elif isinstance(value, dict):
        for k, v in value.items():
            _flatten(f"{prefix}.{k}" if prefix else str(k), v, out)


def capture(db: Session, user: User, label: str) -> Snapshot:
    report = dashboard.report(db, user.org_id)
    head = db.scalar(
        select(LedgerBlock.block_hash)
        .where(LedgerBlock.org_id == user.org_id)
        .order_by(LedgerBlock.index.desc())
        .limit(1)
    )
    snap = Snapshot(
        org_id=user.org_id, label=label, taken_by=user.id, ledger_head=head,
        metrics={"taken_at": datetime.now(UTC).isoformat(), "sections": report["sections"]},
    )  # fmt: skip
    # sérialisation JSON sûre (dates, énumérations)
    import json

    snap.metrics = json.loads(json.dumps(snap.metrics, default=str))
    db.add(snap)
    db.flush()
    return snap


def get_snapshot(db: Session, org_id: uuid.UUID, snapshot_id: uuid.UUID) -> Snapshot:
    snap = db.get(Snapshot, snapshot_id)
    if snap is None or snap.org_id != org_id:
        raise not_found()
    return snap


def compare(before: Snapshot, after: Snapshot) -> dict[str, Any]:
    """Écart indicateur par indicateur (numériques seulement)."""
    a: dict[str, float] = {}
    b: dict[str, float] = {}
    _flatten("", before.metrics.get("sections", {}), a)
    _flatten("", after.metrics.get("sections", {}), b)
    rows = []
    for key in sorted(set(a) | set(b)):
        x, y = a.get(key), b.get(key)
        rows.append({"indicator": key, "before": x, "after": y,
                     "delta": None if x is None or y is None else round(y - x, 6)})  # fmt: skip
    return {
        "before": {"id": before.id, "label": before.label, "created_at": before.created_at,
                   "ledger_head": before.ledger_head},
        "after": {"id": after.id, "label": after.label, "created_at": after.created_at,
                  "ledger_head": after.ledger_head},
        "changed": [r for r in rows if r["delta"] not in (0, 0.0)],
        "unchanged": sum(1 for r in rows if r["delta"] in (0, 0.0)),
    }  # fmt: skip


# --- Détection de changements ------------------------------------------------------------------


def changes_since(db: Session, org_id: uuid.UUID, since: datetime) -> dict[str, Any]:
    """Ce qui est nouveau ou a disparu depuis `since` (dates portées par les enregistrements)."""

    def count(model: Any, *where: Any) -> int:
        return int(db.scalar(select(func.count()).select_from(model).where(*where)) or 0)

    new_assets = list(db.scalars(select(Asset).where(Asset.org_id == org_id, Asset.created_at >= since)
                                 .order_by(Asset.created_at)))  # fmt: skip
    crypto_new = list(db.scalars(select(CryptoAsset).where(
        CryptoAsset.org_id == org_id, CryptoAsset.first_seen >= since)))  # fmt: skip
    crypto_retired = list(db.scalars(select(CryptoAsset).where(
        CryptoAsset.org_id == org_id, CryptoAsset.retired_at >= since)))  # fmt: skip
    return {
        "since": since,
        "assets": {"new": [{"id": a.id, "name": a.name} for a in new_assets],
                   "archived": count(Asset, Asset.org_id == org_id, Asset.archived.is_(True),
                                     Asset.updated_at >= since)},  # fmt: skip
        "observations": {"new": count(Observation, Observation.org_id == org_id,
                                      Observation.first_seen >= since)},  # fmt: skip
        "crypto": {
            "new": [{"asset_id": c.asset_id, "algorithm": c.algorithm, "target": c.target,
                     "quantum_vulnerable": c.quantum_vulnerable} for c in crypto_new],
            "retired": [{"asset_id": c.asset_id, "algorithm": c.algorithm, "target": c.target}
                        for c in crypto_retired],
        },
        "findings": {"new": count(TechnicalFinding, TechnicalFinding.org_id == org_id,
                                  TechnicalFinding.first_seen >= since)},  # fmt: skip
        "remediations": {"updated": count(Remediation, Remediation.org_id == org_id,
                                          Remediation.updated_at >= since)},  # fmt: skip
    }  # fmt: skip


# --- Proposition de criticité (suggestion, jamais appliquée) ------------------------------------


def criticality_proposal(db: Session, org_id: uuid.UUID, asset: Asset) -> dict[str, Any]:
    levels = list(db.scalars(
        select(BusinessService.dgssi_level).join(ServiceAsset, ServiceAsset.service_id == BusinessService.id)
        .where(ServiceAsset.asset_id == asset.id, ServiceAsset.org_id == org_id)))  # fmt: skip
    dependents = int(db.scalar(select(func.count()).select_from(Dependency).where(
        Dependency.org_id == org_id, Dependency.target_asset_id == asset.id)) or 0)  # fmt: skip
    x = asset_x_years(db, org_id).get(asset.id)
    factors: list[dict[str, Any]] = []
    if not levels:
        return {"asset_id": asset.id, "current": asset.criticality, "proposed": None,
                "differs": False, "factors": [], "reason": "aucun service métier rattaché : "
                "proposition impossible sans information (rattachez l'actif à un service)"}  # fmt: skip
    base = max(levels)
    factors.append({"factor": "niveau DGSSI du service le plus sensible", "value": base,
                    "effect": f"base = {base}"})  # fmt: skip
    proposed = base
    if asset.internet_exposed and proposed < 4:
        proposed += 1
        factors.append({"factor": "exposé à Internet", "value": True, "effect": "+1"})
    if dependents >= 3 and proposed < 4:
        proposed += 1
        factors.append({"factor": "au moins 3 actifs en dépendent", "value": dependents,
                        "effect": "+1"})  # fmt: skip
    if x is not None:
        factors.append({"factor": "durée de confidentialité X (information)", "value": x,
                        "effect": "n'entre pas dans le calcul (traitée par Q-CLOCK)"})  # fmt: skip
    return {"asset_id": asset.id, "asset_name": asset.name, "current": asset.criticality,
            "proposed": proposed, "differs": proposed != asset.criticality, "factors": factors,
            "reason": "suggestion transparente ; la décision reste humaine (aucune modification)"}  # fmt: skip


# --- Rendu HTML / PDF --------------------------------------------------------------------------


def render_html(title: str, report: dict[str, Any], comparison: dict[str, Any] | None) -> str:
    esc = html.escape

    def section(name: str, data: Any) -> str:
        rows = "".join(
            f"<tr><td>{esc(str(k))}</td><td>{esc(str(v))}</td></tr>"
            for k, v in (data.items() if isinstance(data, dict) else [("valeur", data)])
        )
        return f"<h2>{esc(name)}</h2><table>{rows}</table>"

    body = "".join(section(n, d) for n, d in report["sections"].items())
    cmp_html = ""
    if comparison:
        rows = "".join(
            f"<tr><td>{esc(r['indicator'])}</td><td>{r['before']}</td><td>{r['after']}</td>"
            f"<td>{r['delta']}</td></tr>"
            for r in comparison["changed"]
        )
        cmp_html = (f"<h2>Comparaison « {esc(comparison['before']['label'])} » → "
                    f"« {esc(comparison['after']['label'])} »</h2>"
                    f"<table><tr><th>Indicateur</th><th>Avant</th><th>Après</th><th>Écart</th></tr>"
                    f"{rows}</table>")  # fmt: skip
    return (
        "<!doctype html><html lang='fr'><head><meta charset='utf-8'>"
        f"<title>{esc(title)}</title><style>body{{font-family:sans-serif;margin:2cm}}"
        "table{border-collapse:collapse;margin-bottom:1em}td,th{border:1px solid #999;padding:3px 8px}"
        f"</style></head><body><h1>{esc(title)}</h1><p>Généré le {esc(str(report['generated_at']))}</p>"
        f"{cmp_html}{body}</body></html>"
    )


class PdfUnavailableError(RuntimeError):
    pass


def html_to_pdf(document: str) -> bytes:
    try:
        from weasyprint import HTML
    except (ImportError, OSError) as exc:  # bibliothèques système (pango) absentes
        raise PdfUnavailableError(
            "Export PDF indisponible : WeasyPrint n'est pas installé (extra « reports »)"
        ) from exc
    return HTML(string=document).write_pdf()
