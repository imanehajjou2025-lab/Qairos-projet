"""Qualité statistique du Monte Carlo Mosca : justesse, convergence, absence de biais, stabilité.

Référence : la CDF étant linéaire par morceaux, P(exposé) = P(Z < d+X+Y) a une valeur analytique
(`cdf_at`). Le Monte Carlo doit converger vers elle avec une erreur type binomiale √(p(1-p)/N).
"""

import math
import random
import statistics

import pytest

from app.engines.quantum.risk_engine import DEFAULT_Z_CDF, draw_samples, p_exposure, validate_cdf
from app.engines.quantum.risk_engine.mosca import cdf_at, latest_start

POINTS = validate_cdf(DEFAULT_Z_CDF)
CASES = [(5, 1), (10, 2), (25, 1), (3, 0.5), (40, 4)]


def _se(p: float, n: int) -> float:
    return math.sqrt(max(p * (1 - p), 1e-12) / n)


@pytest.mark.parametrize(("x", "y"), CASES)
def test_estimate_matches_analytic_within_4_standard_errors(x, y):
    n = 10_000  # valeur par défaut de la plateforme
    exact = cdf_at(POINTS, x + y)
    for seed in (0, 1, 42, 2026):
        est = p_exposure(draw_samples(DEFAULT_Z_CDF, n, seed), x, y)
        assert abs(est - exact) <= 4 * _se(exact, n) + 1e-9, (seed, est, exact)


def test_error_shrinks_like_inverse_sqrt_n():
    """RMSE sur 30 graines à N=1 000 puis N=16 000 : le rapport doit être proche de 4."""
    exact = cdf_at(POINTS, 12)

    def rmse(n):
        errs = [p_exposure(draw_samples(DEFAULT_Z_CDF, n, s), 10, 2) - exact for s in range(30)]
        return math.sqrt(sum(e * e for e in errs) / len(errs))

    small, large = rmse(1_000), rmse(16_000)
    assert 2.5 < small / large < 6.0  # attendu ≈ 4
    assert large < 0.006  # précision atteinte à 16 000 tirages


def test_no_bias_across_seeds():
    exact = cdf_at(POINTS, 12)
    est = [p_exposure(draw_samples(DEFAULT_Z_CDF, 5_000, s), 10, 2) for s in range(40)]
    assert abs(statistics.fmean(est) - exact) < 4 * _se(exact, 5_000) / math.sqrt(40) * 1.5


def test_kolmogorov_smirnov_distance_to_declared_cdf():
    n = 20_000
    z = draw_samples(DEFAULT_Z_CDF, n, 5)
    ks = max(abs((i + 1) / n - cdf_at(POINTS, v)) for i, v in enumerate(z))
    assert ks < 1.63 / math.sqrt(n)  # seuil KS à 1 % ≈ 0,0115 pour n = 20 000


def test_default_tail_mass_and_bounds():
    z = draw_samples(DEFAULT_Z_CDF, 20_000, 9)
    assert min(z) >= 0 and max(z) <= 60.0  # horizon de la queue
    assert sum(v > 30 for v in z) / len(z) == pytest.approx(
        0.10, abs=0.01
    )  # le « reste » de la CDF


def test_reproducible_across_processes_and_independent_streams():
    """random.Random(graine).random() est stable entre versions de Python (garantie documentée) ;
    une valeur de référence fige le comportement et détecte tout changement de moteur."""
    z = draw_samples(DEFAULT_Z_CDF, 3, 12345)
    assert z == draw_samples(DEFAULT_Z_CDF, 3, 12345)
    ref = random.Random(12345).random()  # noqa: S311 - simulation, pas de cryptographie
    assert ref == pytest.approx(0.41661987254534116)
    assert draw_samples(DEFAULT_Z_CDF, 1000, 1) != draw_samples(DEFAULT_Z_CDF, 1000, 2)


def test_deadline_precision_and_monotonicity():
    """d* (plus grand délai respectant le seuil) : stable d'une graine à l'autre à ±0,5 an
    et décroissant quand X (durée de confidentialité) augmente."""
    n = 10_000
    starts = [
        latest_start(draw_samples(DEFAULT_Z_CDF, n, s), 5, 1, 0.2) for s in (0, 1, 2, 3, 4, 5)
    ]
    assert all(v is not None for v in starts)
    assert max(starts) - min(starts) < 0.5
    by_x = [latest_start(draw_samples(DEFAULT_Z_CDF, n, 1), x, 1, 0.2) for x in (2, 5, 8, 11)]
    ranked = [-1.0 if v is None else v for v in by_x]  # None = déjà en retard
    assert ranked == sorted(ranked, reverse=True) and by_x[-1] is None
