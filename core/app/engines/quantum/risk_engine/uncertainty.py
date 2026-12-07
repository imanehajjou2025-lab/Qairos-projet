"""Exposition sous incertitude : calcul analytique exact quand tout est déterministe, Monte Carlo
seulement quand une grandeur est réellement incertaine.

Règle (Mosca) : exposé si d + Y_eff + X > Z, avec Y_eff = Y / capacité.
Marge M = Z − X − Y_eff : P(exposé à la date de début d) = P(M < d) et le délai maximal d* tel que
P ≤ seuil est le quantile de M au niveau du seuil. Si X, Y et la capacité sont fixes, M ne dépend
que de Z : sa loi est la CDF déclarée, donc P et d* s'obtiennent par **calcul exact**.
(aucun tirage).
Sinon on tire (Z, X, Y, capacité) avec une graine propre à l'actif, donc reproductible.
"""

import math
import random
from dataclasses import dataclass, field
from typing import Any

from app.engines.quantum.risk_engine.mosca import (
    ParameterError,
    cdf_at,
    inverse_cdf,
    validate_cdf,
)


@dataclass(frozen=True)
class Triangular:
    """Loi triangulaire (min, mode, max) : estimation d'expert à trois points."""

    low: float
    mode: float
    high: float

    def __post_init__(self) -> None:
        if not (0 <= self.low <= self.mode <= self.high) or self.high <= 0:
            raise ParameterError("Loi triangulaire invalide : 0 ≤ min ≤ mode ≤ max requis")

    def draw(self, rng: random.Random) -> float:
        if self.high == self.low:
            return self.mode
        return rng.triangular(self.low, self.high, self.mode)

    @property
    def is_fixed(self) -> bool:
        return self.low == self.high


@dataclass(frozen=True)
class Uncertainty:
    """Grandeurs incertaines d'un actif ; `None` = valeur déterministe."""

    y: Triangular | None = None  # durée de migration (années)
    x: Triangular | None = None  # durée d'exposition / de confidentialité (années)
    capacity: Triangular | None = None  # part de ressources disponibles, dans ]0, 1]

    def __post_init__(self) -> None:
        if self.capacity is not None and (self.capacity.low <= 0 or self.capacity.high > 1):
            raise ParameterError("La capacité doit rester dans ]0, 1]")

    @property
    def deterministic(self) -> bool:
        return all(v is None or v.is_fixed for v in (self.y, self.x, self.capacity))


@dataclass(frozen=True)
class Exposure:
    p_exposure: float
    d_star: float | None  # None = en retard
    method: str  # "analytic" | "monte_carlo"
    runs: int | None = None
    p_ci95: tuple[float, float] | None = None
    margin_years: dict[str, float] = field(default_factory=dict)  # P10 / P50 / P90 de M

    def as_details(self) -> dict[str, Any]:
        return {
            "method": self.method, "runs": self.runs,
            "p_ci95": list(self.p_ci95) if self.p_ci95 else None,
            "margin_years": self.margin_years,
        }  # fmt: skip


def _quantile(sorted_values: list[float], q: float) -> float:
    return sorted_values[min(int(q * len(sorted_values)), len(sorted_values) - 1)]


def evaluate(
    cdf: dict[float, float],
    *,
    x: float,
    y: float,
    threshold: float,
    uncertainty: Uncertainty | None = None,
    start_delay: float = 0.0,
    runs: int = 10_000,
    seed: int = 0,
    stream_key: str = "",
) -> Exposure:
    """P(exposé) si la migration démarre dans `start_delay` ans, et délai maximal d*."""
    points = validate_cdf(cdf)
    unc = uncertainty or Uncertainty()
    if unc.deterministic:
        y_eff = (unc.y.mode if unc.y else y) / (unc.capacity.mode if unc.capacity else 1.0)
        x_eff = unc.x.mode if unc.x else x
        shift = x_eff + y_eff
        d_star = inverse_cdf(points, threshold) - shift
        return Exposure(
            p_exposure=cdf_at(points, start_delay + shift),
            d_star=None if d_star < 0 else d_star,
            method="analytic",
            margin_years={
                "p10": inverse_cdf(points, 0.1) - shift,
                "p50": inverse_cdf(points, 0.5) - shift,
                "p90": inverse_cdf(points, 0.9) - shift,
            },
        )
    ty = unc.y or Triangular(y, y, y)
    tx = unc.x or Triangular(x, x, x)
    tc = unc.capacity or Triangular(1.0, 1.0, 1.0)
    rng = random.Random(f"{seed}:{stream_key}")  # noqa: S311 - simulation, pas de cryptographie
    margins = sorted(
        inverse_cdf(points, rng.random()) - tx.draw(rng) - ty.draw(rng) / tc.draw(rng)
        for _ in range(runs)
    )
    exposed = sum(1 for m in margins if m < start_delay) / runs
    half = 1.96 * math.sqrt(max(exposed * (1 - exposed), 1e-12) / runs)
    d_star = _quantile(margins, threshold)
    return Exposure(
        p_exposure=exposed,
        d_star=None if d_star < 0 else d_star,
        method="monte_carlo",
        runs=runs,
        p_ci95=(max(0.0, exposed - half), min(1.0, exposed + half)),
        margin_years={
            "p10": _quantile(margins, 0.1),
            "p50": _quantile(margins, 0.5),
            "p90": _quantile(margins, 0.9),
        },
    )
