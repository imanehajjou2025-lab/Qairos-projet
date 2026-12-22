"""Phase 3 — matrice commune aux 10 importeurs : fichier vide, tronqué, binaire, réimport, SARIF.

Complète les tests par outil (test_p3a_importers, test_s2_real_reports) sans les répéter.
Les fichiers valides utilisés pour le réimport sont des ÉCHANTILLONS (voir ces modules)."""

import pytest

from tests.test_p3a_importers import NMAP, SARIF, _run, env  # noqa: F401

TOOLS = {
    "nmap": "x.xml", "trivy": "x.json", "lynis": "x.dat", "openvas": "x.xml", "openscap": "x.xml",
    "zap": "x.json", "gitleaks": "x.json", "checkov": "x.json", "sarif": "x.sarif", "sonarcloud": "x.json", "amass": "x.json", "spiderfoot": "x.json",
}  # fmt: skip


@pytest.mark.parametrize("tool", sorted(TOOLS))
@pytest.mark.parametrize("data", [b"", b"   \n", b"\x00\x01\x02\xff\xfe", NMAP[:60]],
                         ids=["vide", "blancs", "binaire", "tronque"])
def test_every_importer_rejects_empty_binary_truncated(client, env, tool, data):  # noqa: F811
    if tool == "nmap" and data == NMAP[:60]:
        pass  # tronqué : XML invalide pour nmap aussi
    rep, obs = _run(client, env, tool, f"reports/{tool}/{TOOLS[tool]}", data)
    assert rep["results"][0]["outcome"] in ("failed", "skipped", "rejected"), rep["results"]
    assert obs == []


def test_generic_sarif_import_is_traced_and_idempotent(client, env):  # noqa: F811
    rep, obs = _run(client, env, "sarif", "reports/sarif/a.sarif", SARIF)
    assert rep["status"] == "success"
    assert obs and all(o["source_tool"] == "sarif" for o in obs)
    n = len(obs)
    _, again = _run(client, env, "sarif", "reports/sarif/a.sarif", SARIF)
    assert len(again) == n  # pas de doublon


def test_sarif_rejects_non_sarif_json(client, env):  # noqa: F811
    rep, obs = _run(client, env, "sarif", "reports/sarif/a.sarif", b'{"autre": 1}')
    assert rep["results"][0]["outcome"] == "failed" and obs == []
