"""Q-CLOCK : orchestre les deux moteurs (risque quantique, temporel) à partir des données."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engines.quantum.risk_engine import (
    CRITICALITY_WEIGHT,
    DEFAULT_Y_YEARS,
    DEFAULT_Z_CDF,
    ParameterError,
    Triangular,
    Uncertainty,
    evaluate,
    validate_cdf,
)
from app.engines.quantum.risk_engine.portfolio import Job, simulate
from app.engines.quantum.temporal_engine import clock_state, deadline_date
from app.models import (
    Asset,
    CryptoAsset,
    MigrationEstimate,
    QuantumAssessment,
    QuantumParameters,
)
from app.services.crypto.classify import CryptoUsage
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


def build_uncertainty(spec: dict[str, Any] | None, x: float, y: float) -> Uncertainty | None:
    """Convertit la saisie `{y:{min,max}, x:{min,max}, capacity:{min,mode,max}}` en lois
    triangulaires dont le mode est la valeur déterministe (Y de l'estimation, X du service)."""
    if not spec:
        return None
    try:
        parts: dict[str, Triangular] = {}
        if spec.get("y"):
            parts["y"] = Triangular(float(spec["y"]["min"]), y, float(spec["y"]["max"]))
        if spec.get("x"):
            parts["x"] = Triangular(float(spec["x"]["min"]), x, float(spec["x"]["max"]))
        if spec.get("capacity"):
            c = spec["capacity"]
            parts["capacity"] = Triangular(float(c["min"]), float(c["mode"]), float(c["max"]))
        return Uncertainty(**parts)
    except (KeyError, TypeError, ValueError) as exc:
        raise ParameterError(f"Incertitude invalide : {exc}") from exc


def assess_org(db: Session, org_id: uuid.UUID, today: Any = None) -> dict[str, int]:
    params = parameters_view(db, org_id)
    cdf = {float(k): v for k, v in params["z_cdf"].items()}
    assets = list(
        db.scalars(select(Asset).where(Asset.org_id == org_id, Asset.archived.is_(False)))
    )
    vulnerable_ids = set(
        db.scalars(
            select(CryptoAsset.asset_id).where(
                CryptoAsset.org_id == org_id,
                CryptoAsset.quantum_vulnerable.is_(True),
                # Mosca = confidentialité (« collecter maintenant, déchiffrer plus tard ») : seuls
                # l'échange de clés et le chiffrement comptent. Une signature vulnérable ne
                # permet pas de lire un trafic passé ; elle relève des échéances NIST IR 8547.
                CryptoAsset.usage != CryptoUsage.SIGNATURE,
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
        unc = build_uncertainty(
            estimates[asset.id].uncertainty if asset.id in estimates else None, x, y
        )
        if vulnerable:
            result = evaluate(
                cdf, x=x, y=y, threshold=params["threshold"], uncertainty=unc,
                runs=params["runs"], seed=params["seed"], stream_key=str(asset.id),
            )  # fmt: skip
            weight = CRITICALITY_WEIGHT.get(asset.criticality, 0.5) * (
                1.5 if asset.internet_exposed else 1.0
            )
            p, d_star = result.p_exposure, result.d_star
            details = {**result.as_details(), "threshold": params["threshold"],
                       "seed": params["seed"]}  # fmt: skip
        else:
            p, d_star, weight, details = 0.0, None, 0.0, {"method": "none"}
        row = existing.get(asset.id) or QuantumAssessment(org_id=org_id, asset_id=asset.id)
        row.vulnerable = vulnerable
        row.x_years, row.y_years, row.y_source = x, y, y_source
        row.p_exposure = p
        row.d_star_years = None if d_star is None else round(d_star, 2)
        row.deadline_date = deadline_date(day, d_star) if vulnerable else None
        row.late = vulnerable and d_star is None
        row.state = clock_state(d_star, vulnerable)
        row.priority_score = round(p * weight, 4)
        row.parameters_version = params["version"]
        row.details = details
        row.computed_at = now
        db.add(row)
        evaluated += 1
        late += int(row.late)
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


def what_if(
    db: Session,
    org_id: uuid.UUID,
    asset_ids: list[uuid.UUID] | None,
    scenarios: list[dict[str, Any]],
) -> dict[str, Any]:
    """Scénarios de transition sur les actifs vulnérables, sans rien enregistrer."""
    params = parameters_view(db, org_id)
    cdf = {float(k): v for k, v in params["z_cdf"].items()}
    vulnerable_ids = set(
        db.scalars(
            select(CryptoAsset.asset_id).where(
                CryptoAsset.org_id == org_id,
                CryptoAsset.quantum_vulnerable.is_(True),
                # Mosca = confidentialité (« collecter maintenant, déchiffrer plus tard ») : seuls
                # l'échange de clés et le chiffrement comptent. Une signature vulnérable ne
                # permet pas de lire un trafic passé ; elle relève des échéances NIST IR 8547.
                CryptoAsset.usage != CryptoUsage.SIGNATURE,
                CryptoAsset.retired_at.is_(None),
                CryptoAsset.asset_id.is_not(None),
            )
        )
    )
    stmt = select(Asset).where(Asset.org_id == org_id, Asset.id.in_(vulnerable_ids))
    if asset_ids is not None:
        stmt = stmt.where(Asset.id.in_(asset_ids))
    assets = list(db.scalars(stmt.order_by(Asset.name)))
    estimates = {e.asset_id: e for e in db.scalars(
        select(MigrationEstimate).where(MigrationEstimate.org_id == org_id))}  # fmt: skip
    x_by_asset = asset_x_years(db, org_id)
    out = []
    for sc in scenarios:
        rows = []
        for asset in assets:
            x = float(x_by_asset.get(asset.id, 0))
            y0, _ = migration_years(asset, estimates)
            y = y0 * sc.get("y_factor", 1.0)
            base = estimates[asset.id].uncertainty if asset.id in estimates else None
            spec = {**(base or {}), **{k: sc[k] for k in ("capacity", "y") if k in sc}}
            res = evaluate(
                cdf, x=x, y=y, threshold=params["threshold"],
                uncertainty=build_uncertainty(spec, x, y),
                start_delay=sc.get("start_delay_years", 0.0),
                runs=params["runs"], seed=params["seed"], stream_key=str(asset.id),
            )  # fmt: skip
            rows.append({
                "asset_id": asset.id, "asset_name": asset.name,
                "x_years": x, "y_years": round(y, 2),
                "p_exposure": round(res.p_exposure, 4),
                "d_star_years": None if res.d_star is None else round(res.d_star, 2),
                "late": res.d_star is None, **res.as_details(),
            })  # fmt: skip
        out.append({
            "name": sc["name"],
            "assets": rows,
            "late_count": sum(1 for r in rows if r["late"]),
            "mean_p_exposure": round(sum(r["p_exposure"] for r in rows) / len(rows), 4)
            if rows else 0.0,
        })  # fmt: skip
    return {"parameters_version": params["version"], "scenarios": out}


def portfolio(
    db: Session,
    org_id: uuid.UUID,
    asset_ids: list[uuid.UUID] | None,
    *,
    teams: int,
    cdf_scale: dict[str, float] | None,
    y_spread: float,
) -> dict[str, Any]:
    """Simulation du portefeuille de migrations (équipe partagée, Z unique, CDF incertaine)."""
    params = parameters_view(db, org_id)
    cdf = {float(k): v for k, v in params["z_cdf"].items()}
    vulnerable_ids = set(
        db.scalars(
            select(CryptoAsset.asset_id).where(
                CryptoAsset.org_id == org_id, CryptoAsset.quantum_vulnerable.is_(True),
                CryptoAsset.usage != CryptoUsage.SIGNATURE, CryptoAsset.retired_at.is_(None),
                CryptoAsset.asset_id.is_not(None),
            )
        )
    )  # fmt: skip
    stmt = select(Asset).where(Asset.org_id == org_id, Asset.id.in_(vulnerable_ids))
    if asset_ids is not None:
        stmt = stmt.where(Asset.id.in_(asset_ids))
    assets = list(db.scalars(stmt))
    estimates = {e.asset_id: e for e in db.scalars(
        select(MigrationEstimate).where(MigrationEstimate.org_id == org_id))}  # fmt: skip
    priority = {a.asset_id: a.priority_score for a in db.scalars(
        select(QuantumAssessment).where(QuantumAssessment.org_id == org_id))}  # fmt: skip
    x_by_asset = asset_x_years(db, org_id)
    assets.sort(key=lambda a: (-(priority.get(a.id) or 0.0), a.name))
    jobs = [
        Job(key=str(a.id), x=float(x_by_asset.get(a.id, 0)),
            y=migration_years(a, estimates)[0], y_spread=y_spread)
        for a in assets
    ]  # fmt: skip
    scale = (Triangular(cdf_scale["low"], cdf_scale["mode"], cdf_scale["high"])
             if cdf_scale else None)
    result = simulate(cdf, jobs, teams=teams, cdf_scale=scale, runs=params["runs"],
                      seed=params["seed"])  # fmt: skip
    # comparaison avec le calcul actif par actif (équipes illimitées, Z non partagé non corrélé) :
    unlimited = simulate(cdf, jobs, teams=len(jobs), cdf_scale=scale, runs=params["runs"],
                         seed=params["seed"])  # fmt: skip
    names = {str(a.id): a.name for a in assets}
    for row in result["per_asset"]:  # type: ignore[attr-defined]
        row["asset_name"] = names[row["key"]]
        row["asset_id"] = row.pop("key")
    result["baseline_unlimited_teams"] = {
        "expected_exposed": unlimited["expected_exposed"],
        "p_at_least_one_exposed": unlimited["p_at_least_one_exposed"],
    }
    result["parameters_version"] = params["version"]
    result["assumptions"] = {"order": "priorité décroissante (priority_score)",
                             "cdf_scale": cdf_scale, "y_spread": y_spread}  # fmt: skip
    return result
