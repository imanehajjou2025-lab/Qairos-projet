"""M9 : paramètres de méthode, niveaux, projection quantique, suggestions de risques."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engines.quantum.risk_engine import cdf_at, validate_cdf
from app.engines.risk import (
    DEFAULT_BANDS,
    DEFAULT_IMPACT_LABELS,
    DEFAULT_LIKELIHOOD_LABELS,
    band_for,
    level_of,
)
from app.models import (
    Asset,
    QuantumAssessment,
    Risk,
    RiskLink,
    RiskSettings,
    TechnicalFinding,
)
from app.services.quantum import parameters_view

DEFAULT_SCENARIOS = [
    (
        "Collecte maintenant, déchiffrement plus tard",
        "Des données chiffrées avec un algorithme vulnérable au quantique sont captées aujourd'hui "
        "puis déchiffrées quand un ordinateur quantique capable existera.",
        "Menace : adversaire disposant à terme d'un ordinateur quantique (« HNDL »)",
    ),
    (
        "Exploitation d'une vulnérabilité connue",
        "Exploitation d'une CVE applicable sur un actif exposé.",
        "Menace : attaquant externe opportuniste",
    ),
    (
        "Compromission de comptes privilégiés",
        "Usage abusif ou vol de comptes à privilèges.",
        "Menace : attaquant interne ou externe",
    ),
    (
        "Fuite de secrets dans le code ou la configuration",
        "Clés, jetons ou mots de passe exposés.",
        "Menace : attaquant exploitant des secrets divulgués",
    ),
]


def settings_view(db: Session, org_id: uuid.UUID) -> dict[str, Any]:
    row = db.scalar(select(RiskSettings).where(RiskSettings.org_id == org_id))
    if row is None:
        return {
            "likelihood_labels": DEFAULT_LIKELIHOOD_LABELS,
            "impact_labels": DEFAULT_IMPACT_LABELS,
            "bands": DEFAULT_BANDS,
            "acceptance_max_level": 4,
            "is_default": True,
        }
    return {
        "likelihood_labels": row.likelihood_labels,
        "impact_labels": row.impact_labels,
        "bands": row.bands,
        "acceptance_max_level": row.acceptance_max_level,
        "is_default": False,
    }


def compute_levels(db: Session, org_id: uuid.UUID, risk: Risk) -> None:
    bands = settings_view(db, org_id)["bands"]
    risk.level = level_of(risk.likelihood, risk.impact)
    risk.band = band_for(risk.level, bands)
    if risk.residual_likelihood and risk.residual_impact:
        risk.residual_level = level_of(risk.residual_likelihood, risk.residual_impact)
        risk.residual_band = band_for(risk.residual_level, bands)
    else:
        risk.residual_level = risk.residual_band = None


def quantum_assets_of(db: Session, org_id: uuid.UUID, risk_id: uuid.UUID) -> list[uuid.UUID]:
    """Actifs liés au risque (directement) dont l'évaluation quantique est applicable."""
    linked = set(
        db.scalars(
            select(RiskLink.asset_id).where(
                RiskLink.risk_id == risk_id, RiskLink.asset_id.is_not(None)
            )
        )
    )
    if not linked:
        return []
    return list(
        db.scalars(
            select(QuantumAssessment.asset_id).where(
                QuantumAssessment.org_id == org_id,
                QuantumAssessment.asset_id.in_(linked),
                QuantumAssessment.vulnerable.is_(True),
            )
        )
    )


def projection(db: Session, org_id: uuid.UUID, risk: Risk, years: int = 10) -> dict[str, Any]:
    """Risque projeté : niveau × P(Z ≤ t) pour t = 0…years, si le risque touche un actif
    vulnérable au quantique ; sinon la série reste plate (pas d'effet quantique)."""
    quantum_assets = quantum_assets_of(db, org_id, risk.id)
    params = parameters_view(db, org_id)
    points = validate_cdf({float(k): v for k, v in params["z_cdf"].items()})
    series = []
    for t in range(years + 1):
        p = cdf_at(points, float(t)) if quantum_assets else 0.0
        series.append(
            {
                "year": t,
                "probability": round(p, 4),
                "projected_level": round(risk.level * p, 2)
                if quantum_assets
                else float(risk.level),
            }
        )
    return {
        "risk_id": risk.id,
        "quantum_related": bool(quantum_assets),
        "base_level": risk.level,
        "parameters_version": params["version"],
        "series": series,
    }


def suggestions(db: Session, org_id: uuid.UUID) -> list[dict[str, Any]]:
    """Situations qui méritent un risque et n'en ont pas (aucune création automatique)."""
    covered_assets = set(
        db.scalars(
            select(RiskLink.asset_id).where(
                RiskLink.org_id == org_id, RiskLink.asset_id.is_not(None)
            )
        )
    )
    covered_findings = set(
        db.scalars(
            select(RiskLink.finding_id).where(
                RiskLink.org_id == org_id, RiskLink.finding_id.is_not(None)
            )
        )
    )
    names = {a.id: a.name for a in db.scalars(select(Asset).where(Asset.org_id == org_id))}
    out: list[dict[str, Any]] = []
    for q in db.scalars(
        select(QuantumAssessment).where(
            QuantumAssessment.org_id == org_id, QuantumAssessment.late.is_(True)
        )
    ):
        if q.asset_id not in covered_assets:
            out.append(
                {
                    "kind": "quantum_late",
                    "asset_id": q.asset_id,
                    "finding_id": None,
                    "title": f"Exposition quantique de « {names.get(q.asset_id)} » (en retard)",
                    "suggested_likelihood": 4,
                    "suggested_impact": 4,
                    "scenario": DEFAULT_SCENARIOS[0][0],
                }
            )
    for f in db.scalars(
        select(TechnicalFinding).where(
            TechnicalFinding.org_id == org_id,
            TechnicalFinding.priority_band >= 4,
            TechnicalFinding.status == "open",
        )
    ):
        if f.id not in covered_findings and f.applicability.value != "not_applicable":
            out.append(
                {
                    "kind": "finding",
                    "asset_id": f.asset_id,
                    "finding_id": f.id,
                    "title": f"{f.cve_id} sur « {names.get(f.asset_id, f.target)} »",
                    "suggested_likelihood": 4,
                    "suggested_impact": 3,
                    "scenario": DEFAULT_SCENARIOS[1][0],
                }
            )
    return out


def now() -> datetime:
    return datetime.now(UTC)
