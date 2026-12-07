"""Monte Carlo sous incertitude réelle : analytique si déterministe, simulation sinon ; scénarios."""

import pytest

from app.engines.quantum.risk_engine import (
    DEFAULT_Z_CDF,
    ParameterError,
    Triangular,
    Uncertainty,
    cdf_at,
    evaluate,
    inverse_cdf,
    validate_cdf,
)
from app.models import Role
from tests.test_p3c_qclock import _env

API = "/api/v1"
POINTS = validate_cdf(DEFAULT_Z_CDF)


def test_deterministic_inputs_use_the_exact_computation_not_a_simulation():
    r = evaluate(DEFAULT_Z_CDF, x=5, y=1, threshold=0.2)
    assert r.method == "analytic" and r.runs is None and r.p_ci95 is None
    assert r.p_exposure == pytest.approx(cdf_at(POINTS, 6))  # valeur exacte, pas estimée
    assert r.d_star == pytest.approx(inverse_cdf(POINTS, 0.2) - 6)
    # une loi « figée » (min = mode = max) reste déterministe
    fixed = Uncertainty(y=Triangular(1, 1, 1))
    assert evaluate(DEFAULT_Z_CDF, x=5, y=1, threshold=0.2, uncertainty=fixed).method == "analytic"
    # report du début : P(Z < d + X + Y)
    late = evaluate(DEFAULT_Z_CDF, x=5, y=1, threshold=0.2, start_delay=4)
    assert late.p_exposure == pytest.approx(cdf_at(POINTS, 10)) and late.p_exposure > r.p_exposure


def test_uncertain_inputs_are_simulated_reproducibly_with_a_confidence_interval():
    unc = Uncertainty(y=Triangular(0.5, 1, 4), capacity=Triangular(0.4, 0.7, 1.0))
    kw = {"x": 5, "y": 1, "threshold": 0.2, "uncertainty": unc, "runs": 20_000, "seed": 7}
    a = evaluate(DEFAULT_Z_CDF, stream_key="a", **kw)
    assert a.method == "monte_carlo" and a.runs == 20_000
    lo, hi = a.p_ci95
    assert lo < a.p_exposure < hi and hi - lo < 0.02
    assert a == evaluate(DEFAULT_Z_CDF, stream_key="a", **kw)  # reproductible
    assert a != evaluate(DEFAULT_Z_CDF, stream_key="b", **kw)  # flux propre à l'actif


def test_simulation_converges_to_the_exact_value_when_uncertainty_vanishes():
    exact = evaluate(DEFAULT_Z_CDF, x=5, y=1, threshold=0.2)
    tiny = Uncertainty(y=Triangular(0.99, 1, 1.01))  # incertitude quasi nulle
    sim = evaluate(
        DEFAULT_Z_CDF, x=5, y=1, threshold=0.2, uncertainty=tiny, runs=100_000, seed=3,
        stream_key="t",
    )  # fmt: skip
    assert sim.method == "monte_carlo"
    assert sim.p_exposure == pytest.approx(exact.p_exposure, abs=0.006)
    assert sim.d_star == pytest.approx(exact.d_star, abs=0.1)


def test_less_capacity_and_longer_durations_increase_exposure():
    def p(unc):
        return evaluate(
            DEFAULT_Z_CDF, x=5, y=2, threshold=0.2, uncertainty=unc, runs=20_000, seed=1,
            stream_key="k",
        ).p_exposure  # fmt: skip

    full = p(Uncertainty(capacity=Triangular(0.9, 1, 1)))
    half = p(Uncertainty(capacity=Triangular(0.4, 0.5, 0.6)))
    assert half > full
    assert p(Uncertainty(x=Triangular(5, 8, 12))) > p(Uncertainty(x=Triangular(1, 3, 5)))


def test_invalid_laws_are_rejected():
    for bad in ((3, 2, 4), (-1, 1, 2), (0, 0, 0)):
        with pytest.raises(ParameterError):
            Triangular(*bad)
    with pytest.raises(ParameterError):
        Uncertainty(capacity=Triangular(0.5, 1.0, 1.5))  # capacité > 100 %
    with pytest.raises(ParameterError):
        Uncertainty(capacity=Triangular(0.0, 0.5, 1.0))  # capacité nulle


# --- API ---------------------------------------------------------------------------------


def test_estimate_with_uncertainty_drives_the_assessment(client, org_a, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db, years=8)
    client.post(f"{API}/quantum/assess", headers=analyst)
    base = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    assert base["details"]["method"] == "analytic"
    body = {
        "years": 2,
        "uncertainty": {"y": {"min": 1, "max": 6}, "capacity": {"min": 0.5, "mode": 0.8, "max": 1}},
    }
    r = client.put(f"{API}/quantum/migration-estimates/{asset['id']}", headers=analyst, json=body)
    assert r.status_code == 200 and r.json()["uncertainty"]["capacity"]["mode"] == 0.8
    client.post(f"{API}/quantum/assess", headers=analyst)
    clk = client.get(f"{API}/quantum/clock/{asset['id']}", headers=analyst).json()
    assert clk["details"]["method"] == "monte_carlo" and clk["details"]["p_ci95"]
    bad = {"years": 2, "uncertainty": {"y": {"min": 5, "max": 1}}}
    assert (
        client.put(
            f"{API}/quantum/migration-estimates/{asset['id']}", headers=analyst, json=bad
        ).status_code
        == 422
    )


def test_what_if_compares_transition_scenarios_without_writing(client, org_a, org_b, login, db):
    rssi, analyst, asset = _env(client, org_a, login, db, years=10)
    before = client.get(f"{API}/quantum/assessments", headers=analyst).json()
    body = {
        "scenarios": [
            {"name": "référence"},
            {"name": "hybride d'abord", "y_factor": 0.5},
            {"name": "équipe réduite", "capacity": {"min": 0.3, "mode": 0.5, "max": 0.7}},
            {"name": "début différé de 3 ans", "start_delay_years": 3},
        ]
    }
    r = client.post(f"{API}/quantum/what-if", headers=analyst, json=body)
    assert r.status_code == 200, r.text
    sc = {s["name"]: s for s in r.json()["scenarios"]}
    p = {k: v["assets"][0]["p_exposure"] for k, v in sc.items()}
    assert p["hybride d'abord"] < p["référence"] < p["début différé de 3 ans"]
    assert p["équipe réduite"] > p["référence"]
    assert sc["référence"]["assets"][0]["method"] == "analytic"
    assert sc["équipe réduite"]["assets"][0]["method"] == "monte_carlo"  # capacité incertaine
    assert (
        client.get(f"{API}/quantum/assessments", headers=analyst).json() == before
    )  # rien d'écrit
    # validations, rôles et cloisonnement
    assert (
        client.post(f"{API}/quantum/what-if", headers=analyst, json={"scenarios": []}).status_code
        == 422
    )
    exe = login(org_a.users[Role.EXECUTIVE])
    assert client.post(f"{API}/quantum/what-if", headers=exe, json=body).status_code == 403
    other = client.post(
        f"{API}/quantum/what-if", headers=login(org_b.users[Role.RSSI]), json=body
    ).json()
    assert other["scenarios"][0]["assets"] == []
