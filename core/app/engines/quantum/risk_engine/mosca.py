"""Moteur de risque quantique : théorème de Mosca + Monte Carlo reproductible.

Exposé si  d + Y + X > Z  où X = durée de confidentialité requise, Y = durée de migration,
d = délai avant de commencer la migration, Z = années avant un ordinateur quantique capable
(inconnu : tiré dans une CDF par morceaux paramétrable, hypothèses affichées à l'utilisateur).
Fonctions pures ; tirages avec graine fixée (`random.Random`) donc résultats reproductibles.
"""

import bisect
import random
from dataclasses import dataclass

# Hypothèses de démonstration (modifiables) : {années: P(Z ≤ années)}.
DEFAULT_Z_CDF: dict[float, float] = {5: 0.10, 10: 0.38, 15: 0.60, 20: 0.75, 30: 0.90}
TAIL_HORIZON = 60.0  # au-delà de 30 ans, le reste de la probabilité est réparti jusqu'ici

# Durée de migration Y par défaut selon le type d'actif (années).
DEFAULT_Y_YEARS = {"app": 1.0, "cloud": 1.0, "it": 2.0, "network": 2.0, "iot": 3.0, "ot": 4.0}
CRITICALITY_WEIGHT = {1: 0.25, 2: 0.5, 3: 0.75, 4: 1.0}


class ParameterError(ValueError):
    pass


def validate_cdf(cdf: dict[float, float]) -> list[tuple[float, float]]:
    """Points (années, probabilité) triés, strictement croissants, probabilités dans ]0, 1[."""
    if len(cdf) < 2:
        raise ParameterError("La CDF doit comporter au moins deux points")
    points = sorted((float(k), float(v)) for k, v in cdf.items())
    prev_t, prev_p = 0.0, 0.0
    for t, p in points:
        if t <= prev_t or not 0 < p < 1 or p <= prev_p:
            raise ParameterError(
                "La CDF doit être strictement croissante (années > 0, probabilités entre 0 et 1)"
            )
        prev_t, prev_p = t, p
    return points


def inverse_cdf(points: list[tuple[float, float]], u: float) -> float:
    """Quantile exact de Z : inverse de la CDF linéaire par morceaux, de (0, 0) à l'horizon."""
    knots = [(0.0, 0.0), *points, (max(TAIL_HORIZON, points[-1][0] + 1), 1.0)]
    probs = [p for _, p in knots]
    i = min(max(bisect.bisect_left(probs, u), 1), len(knots) - 1)
    (t0, p0), (t1, p1) = knots[i - 1], knots[i]
    return t0 + (u - p0) / (p1 - p0) * (t1 - t0)


def sample_z(rng: random.Random, points: list[tuple[float, float]]) -> float:
    """Transformée inverse : un tirage de Z."""
    return inverse_cdf(points, rng.random())


def cdf_at(points: list[tuple[float, float]], t: float) -> float:
    """P(Z ≤ t) selon la CDF linéaire par morceaux (0 à t = 0, 1 à l'horizon)."""
    knots = [(0.0, 0.0), *points, (max(TAIL_HORIZON, points[-1][0] + 1), 1.0)]
    if t <= 0:
        return 0.0
    for (t0, p0), (t1, p1) in zip(knots, knots[1:], strict=False):
        if t <= t1:
            return p0 + (t - t0) / (t1 - t0) * (p1 - p0)
    return 1.0


def draw_samples(cdf: dict[float, float], runs: int, seed: int) -> list[float]:
    """`runs` tirages de Z, triés (la même série sert à tous les actifs : résultats comparables)."""
    points = validate_cdf(cdf)
    rng = random.Random(seed)  # noqa: S311 - simulation reproductible, aucun usage cryptographique
    return sorted(sample_z(rng, points) for _ in range(runs))


def p_exposure(sorted_z: list[float], x: float, y: float, d: float = 0.0) -> float:
    """Proportion de tirages où d + Y + X > Z."""
    return bisect.bisect_left(sorted_z, d + y + x) / len(sorted_z)


def latest_start(sorted_z: list[float], x: float, y: float, threshold: float) -> float | None:
    """Plus grand d ≥ 0 tel que P(exposition) ≤ seuil ; None si même d = 0 dépasse le seuil."""
    k = int(threshold * len(sorted_z))
    d_star = sorted_z[min(k, len(sorted_z) - 1)] - x - y
    return None if d_star < 0 else d_star


@dataclass(frozen=True)
class Assessment:
    x_years: float
    y_years: float
    p_exposure: float
    d_star: float | None  # None = en retard
    late: bool
    priority_score: float


def assess(
    sorted_z: list[float],
    *,
    x: float,
    y: float,
    threshold: float,
    criticality: int,
    internet_exposed: bool,
    vulnerable: bool,
) -> Assessment:
    """Évalue un actif. Sans algorithme vulnérable au quantique : exposition nulle."""
    if not vulnerable:
        return Assessment(x, y, 0.0, None, False, 0.0)
    p = p_exposure(sorted_z, x, y)
    d_star = latest_start(sorted_z, x, y, threshold)
    weight = CRITICALITY_WEIGHT.get(criticality, 0.5) * (1.5 if internet_exposed else 1.0)
    return Assessment(x, y, p, d_star, d_star is None, round(p * weight, 4))
