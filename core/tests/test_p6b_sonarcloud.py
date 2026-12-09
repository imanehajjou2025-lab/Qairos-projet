"""Importeur SonarCloud. ÉCHANTILLON au format de `GET /api/issues/search` (champs documentés par l'API) :
ce n'est PAS un rapport réel d'un projet SonarCloud (aucun jeton disponible) — l'appel réel reste à valider."""

import json

from tests.test_p3a_importers import _run, env  # noqa: F401

SAMPLE = json.dumps({"projectKey": "demo_app", "issues": [
    {"key": "AZ1", "rule": "python:S5131", "severity": "CRITICAL", "component": "demo_app:src/web.py", "line": 42,
     "message": "Make sure that this HTTP request is not vulnerable to XSS.", "type": "VULNERABILITY", "status": "OPEN"},
    {"key": "AZ2", "rule": "python:S4423", "severity": "MAJOR", "component": "demo_app:src/tls.py", "line": 7,
     "message": "Weak SSL/TLS protocols should not be used.", "type": "SECURITY_HOTSPOT", "status": "TO_REVIEW"},
    {"key": "AZ3", "rule": "python:S1481", "severity": "MINOR", "component": "demo_app:src/a.py", "line": 3,
     "message": "Remove the unused local variable.", "type": "CODE_SMELL", "status": "OPEN"},
]}).encode()


def test_security_issues_imported_code_smells_ignored(client, env):  # noqa: F811
    rep, obs = _run(client, env, "sonarcloud", "reports/sonarcloud/issues.json", SAMPLE)
    assert rep["status"] == "success"
    assert {o["identifier"] for o in obs} == {"python:S5131:AZ1", "python:S4423:AZ2"}
    assert {o["severity"] for o in obs} == {"high", "medium"} and all(o["type"] == "vulnerability" for o in obs)


def test_not_a_sonar_report_is_rejected(client, env):  # noqa: F811
    rep, obs = _run(client, env, "sonarcloud", "reports/sonarcloud/issues.json", b'{"x": 1}')
    assert rep["results"][0]["outcome"] == "failed" and obs == []
