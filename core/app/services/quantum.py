"""Q-CLOCK : orchestre les deux moteurs (risque quantique, temporel) à partir des données."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engines.quantum.risk_engine import (
    DEFAULT_Y_YEARS,
    DEFAULT_Z_CDF,
    assess,
    draw_samples,
    validate_cdf,
)
from app.engines.quantum.temporal_engine import clock_state, deadline_date
from app.models import (
    Asset,
    CryptoAsset,
    MigrationEstimate,
    QuantumAssessment,
    QuantumParameters,
)
from app.services.propagation import asset_x_years


def active_parameters(db: Session, org_id: uuid.UUID) -> QuantumParameters | None:
    return db.scalar(
        select(QuantumParameters).where(
            QuantumParameters.org_id == org_id, QuantumParameters.active.is_(True)
        )
    )


def parameters_view(db: Session, org_id: uuid.UUID) -> dict[str, Any]:
    """Paramètres actifs, ou valeurs par défaut (hypothèses de démonstration) si jamais définis."""
    row = active_parameters(db, org_id)
    if row is None:
        return {"version": 0, "z_cdf": {str(k): v for k, v in DEFAULT_Z_CDF.items()},
                "threshold": 0.2, "runs": 10000, "seed": 2026, "is_default": True,
                "justification": "Hypothèses de démonstration (non calibrées)"}  # fmt: skip
    return {"version": row.version, "z_cdf": row.z_cdf, "threshold": row.threshold,
            "runs": row.runs, "seed": row.seed, "is_default": False,
            "justification": row.justification}  # fmt: skip


def set_parameters(
    db: Session, org_id: uuid.UUID, user_id: uuid.UUID, z_cdf: dict[str, float],
    threshold: float, runs: int, seed: int, justification: str,
) -> QuantumParameters:  # fmt: skip
    validate_cdf({float(k): v for k, v in z_cdf.items()})
    current = active_parameters(db, org_id)
    if current is not None:
        current.active = False
    row = QuantumParameters(
        org_id=org_id, version=(current.version if current else 0) + 1, z_cdf=z_cdf,
        threshold=threshold, runs=runs, seed=seed, active=True, changed_by=user_id,
        justification=justification,
    )  # fmt: skip
    db.add(row)
    db.flush()
    return row


def migration_years(
    asset: Asset, estimates: dict[uuid.UUID, MigrationEstimate]
) -> tuple[float, str]:
    est = estimates.get(asset.id)
    if est is not None:
        return est.years, "manual"
    return DEFAULT_Y_YEARS.get(asset.type.value, 2.0), "default"


def assess_org(db: Session, org_id: uuid.UUID, today: Any = None) -> dict[str, int]:
    params = parameters_view(db, org_id)
    samples = draw_samples(
        {float(k): v for k, v in params["z_cdf"].items()}, params["runs"], params["seed"]
    )
    assets = list(
        db.scalars(select(Asset).where(Asset.org_id == org_id, Asset.archived.is_(False)))
    )
    vulnerable_ids = set(
        db.scalars(
            select(CryptoAsset.asset_id).where(
                CryptoAsset.org_id == org_id,
                CryptoAsset.quantum_vulnerable.is_(True),
                CryptoAsset.retired_at.is_(None),
                CryptoAsset.asset_id.is_not(None),
            )
        )
    )
    estimates = {e.asset_id: e for e in db.scalars(
        select(MigrationEstimate).where(MigrationEstimate.org_id == org_id))}  # fmt: skip
    x_by_asset = asset_x_years(db, org_id)
    existing = {a.asset_id: a for a in db.scalars(
        select(QuantumAssessment).where(QuantumAssessment.org_id == org_id))}  # fmt: skip
    now = datetime.now(UTC)
    day = today or now.date()
    late = 0
    evaluated = 0
    for asset in assets:
        vulnerable = asset.id in vulnerable_ids
        if not vulnerable and asset.id not in existing:
            continue  # rien à évaluer, rien d'ancien à remettre à zéro
        x = float(x_by_asset.get(asset.id, 0))
        y, y_source = migration_years(asset, estimates)
        result = assess(
            samples, x=x, y=y, threshold=params["threshold"], criticality=asset.criticality,
            internet_exposed=asset.internet_exposed, vulnerable=vulnerable,
        )  # fmt: skip
        row = existing.get(asset.id) or QuantumAssessment(org_id=org_id, asset_id=asset.id)
        row.vulnerable = vulnerable
        row.x_years, row.y_years, row.y_source = x, y, y_source
        row.p_exposure = result.p_exposure
        row.d_star_years = None if result.d_star is None else round(result.d_star, 2)
        row.deadline_date = deadline_date(day, result.d_star) if vulnerable else None
        row.late = result.late
        row.state = clock_state(result.d_star, vulnerable)
        row.priority_score = result.priority_score
        row.parameters_version = params["version"]
        row.details = {"runs": params["runs"], "seed": params["seed"],
                       "threshold": params["threshold"]}  # fmt: skip
        row.computed_at = now
        db.add(row)
        evaluated += 1
        late += int(result.late)
    db.flush()
    return {"evaluated": evaluated, "late": late, "parameters_version": params["version"]}


def quantum_colors(db: Session, org_id: uuid.UUID) -> dict[uuid.UUID, dict[str, Any]]:
    """Couleur du calque quantique par actif : gris (sans objet), vert (planifié), orange
    (urgent), rouge (en retard)."""
    palette = {"not_applicable": "grey", "planned": "green", "urgent": "orange", "late": "red"}
    return {
        a.asset_id: {
            "state": a.state,
            "color": palette[a.state],
            "p_exposure": a.p_exposure,
            "deadline": a.deadline_date.isoformat() if a.deadline_date else None,
        }  # fmt: skip
        for a in db.scalars(select(QuantumAssessment).where(QuantumAssessment.org_id == org_id))
    }
