"""S2 — importeurs validés sur de VRAIS rapports d'outils (non écrits à la main).

Chaque fichier de `tests/fixtures/real/` est la sortie brute d'un outil réel exécuté (version notée
dans `docs/LAB_MAROCOMMERCE_VALIDATION.md`), anonymisée uniquement pour les valeurs de secrets.
"""

import json
from pathlib import Path

from tests.test_p3a_importers import _run, env  # noqa: F401

REAL = Path(__file__).parent / "fixtures" / "real"


def test_real_gitleaks_report_never_stores_the_secret(client, env):  # noqa: F811
    data = (REAL / "gitleaks-8.json").read_bytes()
    rep, obs = _run(client, env, "gitleaks", "reports/gitleaks/gitleaks.json", data)
    assert rep["status"] == "success", rep
    assert len(obs) == 1 and obs[0]["type"] == "secret"
    assert obs[0]["normalized"]["rule"] == "github-pat" and obs[0]["normalized"]["line"] == 1
    assert "ghp_" not in json.dumps(obs) + json.dumps(rep)


def test_real_trivy_config_report_imports_failed_misconfigurations(client, env):  # noqa: F811
    data = (REAL / "trivy-0.70-config.json").read_bytes()
    source = json.loads(data)
    failures = sum(
        1
        for r in source["Results"]
        for m in r.get("Misconfigurations", [])
        if m.get("Status") == "FAIL"
    )
    assert failures == 4  # compté dans le rapport source
    rep, obs = _run(client, env, "trivy", "reports/trivy/config.json", data)
    assert rep["status"] == "success", rep
    cfg = [o for o in obs if o["type"] == "configuration"]
    assert len(cfg) == failures  # aucune perte, aucun doublon
    top = {o["identifier"]: o["severity"] for o in cfg}
    assert top["DS-0002:Dockerfile"] == "high" and top["DS-0005:Dockerfile"] == "low"
