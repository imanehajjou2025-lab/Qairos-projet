"""Portefeuille d'actifs à migrer : équipe partagée et incertitude sur la CDF de Z (S6).

Deux dépendances que le calcul actif par actif ignore :
- **Un seul Z pour tous** : l'arrivée d'un ordinateur quantique capable est un événement unique ;
  à chaque tirage, tous les actifs affrontent le même Z (corrélation positive : les actifs sont
  exposés ensemble). D'où des grandeurs de portefeuille (P(au moins un actif exposé), loi du nombre
  d'actifs exposés) que la moyenne des probabilités individuelles ne donne pas.
- **Capacité partagée** : `teams` équipes de migration en parallèle, actifs traités par priorité
  décroissante ; le délai d'attente avant le début de la migration d'un actif (d dans Mosca) n'est
  plus nul mais dépend de la file.
- **Incertitude sur la CDF** : un facteur d'échelle (loi triangulaire) multiplie le Z tiré, commun à
  tous les actifs d'un tirage (la CDF elle-même est mal connue : hypothèse, pas mesure).

Reproductible (graine) ; déterministe à graine égale.
"""

import heapq
import random
from dataclasses import dataclass

from app.engines.quantum.risk_engine.mosca import ParameterError, inverse_cdf, validate_cdf
from app.engines.quantum.risk_engine.uncertainty import Triangular


@dataclass(frozen=True)
class Job:
    key: str
    x: float  # durée de confidentialité (années)
    y: float  # durée de migration (années) pour une équipe
    y_spread: float = 0.0  # incertitude relative sur Y (±, loi triangulaire autour de y)


def _quantile(values: list[float], q: float) -> float:
    return values[min(int(q * len(values)), len(values) - 1)]


def simulate(
    cdf: dict[float, float],
    jobs: list[Job],
    *,
    teams: int,
    cdf_scale: Triangular | None = None,
    runs: int = 10_000,
    seed: int = 0,
) -> dict[str, object]:
    """`jobs` est dans l'ordre de priorité (le premier est migré en premier)."""
    if teams < 1:
        raise ParameterError("Au moins une équipe de migration est requise")
    if not jobs:
        raise ParameterError("Aucun actif à planifier")
    points = validate_cdf(cdf)
    rng = random.Random(f"portfolio:{seed}")  # noqa: S311 - simulation, pas de cryptographie
    scale = cdf_scale or Triangular(1.0, 1.0, 1.0)
    exposed_by_job = [0] * len(jobs)
    counts: list[int] = []
    makespans: list[float] = []
    waits_sum = [0.0] * len(jobs)
    for _ in range(runs):
        # un seul Z pour tout le portefeuille (corrélation)
        z = inverse_cdf(points, rng.random()) * scale.draw(rng)
        free = [0.0] * teams  # instants de disponibilité des équipes
        heapq.heapify(free)
        n_exposed = 0
        end_all = 0.0
        for i, job in enumerate(jobs):
            start = heapq.heappop(free)
            y = job.y if job.y_spread == 0 else Triangular(
                job.y * (1 - job.y_spread), job.y, job.y * (1 + job.y_spread)).draw(rng)
            finish = start + y
            heapq.heappush(free, finish)
            end_all = max(end_all, finish)
            waits_sum[i] += start
            if finish + job.x > z:  # Mosca : d + Y + X > Z
                exposed_by_job[i] += 1
                n_exposed += 1
        counts.append(n_exposed)
        makespans.append(end_all)
    makespans.sort()
    dist: dict[int, int] = {}
    for c in counts:
        dist[c] = dist.get(c, 0) + 1
    return {
        "runs": runs, "teams": teams,
        "per_asset": [
            {"key": j.key, "p_exposure": exposed_by_job[i] / runs,
             "mean_wait_years": waits_sum[i] / runs}
            for i, j in enumerate(jobs)
        ],
        "expected_exposed": sum(counts) / runs,
        "p_at_least_one_exposed": sum(1 for c in counts if c > 0) / runs,
        "p_all_exposed": sum(1 for c in counts if c == len(jobs)) / runs,
        "exposed_count_distribution": {str(k): v / runs for k, v in sorted(dist.items())},
        "makespan_years": {"p50": _quantile(makespans, 0.5), "p90": _quantile(makespans, 0.9)},
    }  # fmt: skip
