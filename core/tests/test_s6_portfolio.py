"""S6 — portefeuille : équipe partagée, Z unique (corrélation), incertitude sur la CDF."""

import pytest

from app.engines.quantum.risk_engine import DEFAULT_Z_CDF
from app.engines.quantum.risk_engine.mosca import ParameterError, cdf_at, validate_cdf
from app.engines.quantum.risk_engine.portfolio import Job, simulate
from app.engines.quantum.risk_engine.uncertainty import Triangular
from app.models import Role
from tests.test_p3c_qclock import _env

API = "/api/v1"
CDF = {float(k): v for k, v in DEFAULT_Z_CDF.items()}


def jobs(n, x=8.0, y=2.0):
    return [Job(key=f"a{i}", x=x, y=y) for i in range(n)]


def test_single_job_matches_the_exact_probability():
    r = simulate(CDF, jobs(1), teams=1, runs=40_000, seed=7)
    exact = cdf_at(validate_cdf(CDF), 8.0 + 2.0)
    assert abs(r["per_asset"][0]["p_exposure"] - exact) < 0.01


def test_a_shared_z_makes_exposures_positively_correlated():
    """P(les deux exposés) dépasse le produit des probabilités individuelles : un seul Z."""
    r = simulate(CDF, jobs(2), teams=2, runs=40_000, seed=3)
    p = [a["p_exposure"] for a in r["per_asset"]]
    assert r["p_all_exposed"] > p[0] * p[1] + 0.05
    assert r["p_all_exposed"] == pytest.approx(p[0], abs=1e-9)  # actifs identiques : tous ensemble


def test_fewer_teams_means_more_exposure_and_waiting():
    many = simulate(CDF, jobs(6), teams=6, runs=8000, seed=1)
    one = simulate(CDF, jobs(6), teams=1, runs=8000, seed=1)
    assert one["expected_exposed"] > many["expected_exposed"]
    assert one["makespan_years"]["p50"] == pytest.approx(12.0)  # 6 migrations × 2 ans
    assert one["per_asset"][5]["mean_wait_years"] == pytest.approx(10.0)
    assert many["per_asset"][5]["mean_wait_years"] == 0.0


def test_cdf_uncertainty_widens_the_portfolio_distribution_and_is_reproducible():
    base = simulate(CDF, jobs(4), teams=2, runs=6000, seed=5)
    unc = simulate(CDF, jobs(4), teams=2, cdf_scale=Triangular(0.6, 1.0, 1.6), runs=6000, seed=5)
    assert unc != base and unc == simulate(
        CDF, jobs(4), teams=2, cdf_scale=Triangular(0.6, 1.0, 1.6), runs=6000, seed=5
    )
    assert simulate(CDF, jobs(4), teams=2, runs=6000, seed=6) != base  # la graine compte


def test_invalid_inputs_are_refused():
    with pytest.raises(ParameterError):
        simulate(CDF, jobs(2), teams=0)
    with pytest.raises(ParameterError):
        simulate(CDF, [], teams=1)


def test_portfolio_api_roles_isolation_and_baseline(client, org_a, org_b, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db, years=10)
    client.post(f"{API}/quantum/assess", headers=analyst)
    r = client.post(f"{API}/quantum/portfolio", headers=analyst, json={"teams": 1})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["per_asset"][0]["asset_id"] == asset["id"] and out["assumptions"]["order"]
    assert out["baseline_unlimited_teams"]["expected_exposed"] <= out["expected_exposed"] + 1e-9
    wide = client.post(f"{API}/quantum/portfolio", headers=analyst,
                       json={"teams": 1, "cdf_scale": {"min": 0.5, "mode": 1, "max": 2}, "y_spread": 0.3})  # fmt: skip
    assert (
        wide.status_code == 200
        and wide.json()["p_at_least_one_exposed"] != out["p_at_least_one_exposed"]
    )
    assert client.post(f"{API}/quantum/portfolio", headers=login(org_a.users[Role.AUDITOR]),
                       json={}).status_code == 403  # fmt: skip
    # une autre organisation n'a aucun actif vulnérable : refus clair, aucune donnée croisée
    other = client.post(
        f"{API}/quantum/portfolio", headers=login(org_b.users[Role.ANALYST]), json={}
    )
    assert other.status_code == 422
