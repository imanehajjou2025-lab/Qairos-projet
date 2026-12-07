"""Phase 4A — Core → service qairos-ai → VRAI modèle Ollama (lent : AI_REAL_TESTS=1).

Prouve la chaîne complète avec un vrai LLM : le Core valide, trace et ne délègue aucune décision.
Les verdicts du validateur de plans dépendent du modèle : on vérifie qu'ils sont produits et
cohérents, pas que le modèle a raison.
"""

import os

import pytest

from app.models import AiAnalysis, AiRequest, MigrationPlan
from tests import test_p4a_real_service as _svc  # noqa: F401  (ajoute ai/ au chemin d'import)
from tests.test_p3c_qclock import _env
from tests.test_p4_ai import _plan_env
from tests.test_p4a_real_service import API, real_ai  # noqa: F401

pytestmark = pytest.mark.skipif(os.environ.get("AI_REAL_TESTS") != "1", reason="AI_REAL_TESTS=1 requis")


def _provider():
    from qairos_ai.config import Settings as AiSettings  # noqa: PLC0415 (chemin ajouté à l'import)
    from qairos_ai.providers.ollama import OllamaProvider  # noqa: PLC0415

    s = AiSettings(_env_file=None, environment="test", ai_quota_backend="memory")
    return OllamaProvider(s)


def test_real_model_analysis_through_core(client, org_a, login, db, real_ai):  # noqa: F811
    real_ai(_provider(), core_timeout=600, ai_request_timeout_seconds=540)
    rssi, analyst, asset = _env(client, org_a, login, db)
    r = client.post(f"{API}/ai/analyze", headers=analyst, json={"type": "asset", "id": asset["id"],
                                                                "question": "Pourquoi cet actif est-il critique ?"})
    assert r.status_code == 201, r.text
    a = r.json()
    print("\nmodèle :", a["model"], "| vérification :", a["verification"], "\nréponse :", a["answer"][:400])
    assert a["status"] == "draft" and a["source"] == "ai" and a["model"].startswith("qwen")
    req = db.query(AiRequest).one()
    assert req.status.value == "ok" and req.latency_ms and len(req.bundle_sha256) == 64
    assert db.query(AiAnalysis).count() == 1


def test_real_model_plan_is_validated_by_core_and_needs_human(client, org_a, login, db, real_ai):  # noqa: F811
    real_ai(_provider(), core_timeout=600, ai_request_timeout_seconds=540)
    rssi, analyst, asset = _plan_env(client, org_a, login, db)
    r = client.post(f"{API}/ai/migration-plan", headers=analyst, json={})
    assert r.status_code == 201, r.text
    plan = r.json()
    print("\nverdicts du Core :", plan["verification"], [s["validation"] for s in plan["steps"]])
    assert plan["status"] == "draft" and plan["steps"]
    assert all("validation" in s for s in plan["steps"])
    assert client.post(f"{API}/ai/migration-plans/{plan['id']}/approve", headers=analyst, json={}).status_code == 403
    assert db.query(MigrationPlan).one().status.value == "draft"  # rien n'est approuvé ni exécuté
