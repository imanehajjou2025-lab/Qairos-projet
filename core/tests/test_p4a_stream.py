# ruff: noqa: F811, I001
"""Phase 4A — relais SSE du Core vers le client (jusqu'au frontend).

Le Core relaie `start`/`delta`/`retry`, mais le seul événement qui fait foi est `result` : il est émis
après validation par le Core (références, validateur de plans) et enregistrement du brouillon.
"""

import json
import time


from app.api import ai as ai_api
from app.models import AiAnalysis, AiRequest, MigrationPlan, Role, User
from app.services import ai as ai_svc
from tests.test_p3c_qclock import _env
from tests.test_p4_ai import _plan_env
from tests.test_p4a_real_service import API, RealService, real_ai  # noqa: F401
from qairos_ai.providers.mock import MockProvider  # noqa: E402,I001


def events(text: str) -> list[tuple[str, object]]:
    out = []
    for block in text.strip().split("\n\n"):
        if block.startswith(":"):
            continue
        ev, data = block.split("\n", 1)
        out.append((ev.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


def test_stream_relays_then_emits_core_validated_draft(client, org_a, login, db, real_ai):
    svc = real_ai(MockProvider(chunk_size=60))
    _, analyst, asset = _env(client, org_a, login, db)
    r = client.post(f"{API}/ai/analyze/stream", headers=analyst,
                    json={"type": "asset", "id": asset["id"]})  # fmt: skip
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    evs = events(r.text)
    names = [e for e, _ in evs]
    assert names[0] == "start" and names[-1] == "result" and names.count("delta") >= 2
    result = evs[-1][1]
    assert result["status"] == "draft" and result["source"] == "ai" and result["id"]
    # le brouillon annoncé existe réellement et la requête est tracée comme réussie
    assert db.query(AiAnalysis).count() == 1
    assert str(db.query(AiAnalysis).one().id) == result["id"]
    assert db.query(AiRequest).one().status.value == "ok"
    assert svc.provider.active == 0


def test_stream_result_is_filtered_by_core_not_raw_model_output(client, org_a, login, db, real_ai):
    fake = "00000000-0000-0000-0000-00000000dead"
    out = json.dumps({
        "answer": "Analyse", "confidence": "high",
        "recommendations": [{"title": "Corriger", "priority": "high",
                             "refs": [{"type": "asset", "id": fake}]}],
        "citations": [{"doc_id": "iso-inventé", "title": "ISO A.99", "excerpt": "inventé"}],
    })  # fmt: skip
    real_ai(MockProvider(script=lambda req, n: out))
    _, analyst, asset = _env(client, org_a, login, db)
    r = client.post(f"{API}/ai/analyze/stream", headers=analyst,
                    json={"type": "asset", "id": asset["id"]})  # fmt: skip
    result = events(r.text)[-1][1]
    assert result["verification"]["rejected_refs"][0]["id"] == fake
    assert result["recommendations"][0]["verified"] is False


def test_stream_plan_is_validated_by_core(client, org_a, login, db, real_ai):
    real_ai(MockProvider(mode="bad_algo"))
    _, analyst, _ = _plan_env(client, org_a, login, db)
    r = client.post(f"{API}/ai/migration-plan/stream", headers=analyst, json={})
    result = events(r.text)[-1]
    assert result[0] == "result" and result[1]["status"] == "draft"
    assert not result[1]["steps"][0]["validation"]["ok"]
    assert db.query(MigrationPlan).count() == 1


def test_stream_error_has_no_result_and_creates_nothing(client, org_a, login, db, real_ai):
    real_ai(MockProvider(mode="truncated"))
    _, analyst, asset = _env(client, org_a, login, db)
    r = client.post(f"{API}/ai/analyze/stream", headers=analyst,
                    json={"type": "asset", "id": asset["id"]})  # fmt: skip
    evs = events(r.text)
    assert evs[-1][0] == "error" and evs[-1][1]["status"] == 502
    assert "result" not in [e for e, _ in evs]
    assert db.query(AiAnalysis).count() == 0
    assert db.query(AiRequest).one().status.value == "error"


def test_stream_quota_error_event(client, org_a, login, db, real_ai):
    real_ai(ai_quota_requests_per_hour_user=1)
    _, analyst, asset = _env(client, org_a, login, db)
    body = {"type": "asset", "id": asset["id"]}
    assert events(client.post(f"{API}/ai/analyze/stream", headers=analyst, json=body).text)[-1][0] == "result"
    last = events(client.post(f"{API}/ai/analyze/stream", headers=analyst, json=body).text)[-1]
    assert last[0] == "error" and last[1]["status"] == 429


def test_stream_requires_permission_and_isolates_orgs(client, org_a, org_b, login, db, real_ai):
    real_ai()
    _, analyst, asset = _env(client, org_a, login, db)
    other = login(org_b.users[Role.ANALYST])
    body = {"type": "asset", "id": asset["id"]}
    assert client.post(f"{API}/ai/analyze/stream", json=body).status_code == 401
    assert client.post(f"{API}/ai/analyze/stream", headers=other, json=body).status_code == 404


def test_client_disconnect_cancels_generation_and_traces(client, org_a, login, db, real_ai):
    """Fermer le flux côté Core (client parti) ferme la connexion amont : le service annule."""
    prov = MockProvider(mode="slow", delay=0.2, chunk_size=20)
    real_ai(prov)
    _, analyst, asset = _env(client, org_a, login, db)
    user = db.query(User).filter(User.email == "analyst@a.test").first() or db.query(User).first()
    org = user.org_id
    from app.services import ai_context as ctx

    b = ctx.Bundle()
    ctx.add_entity(db, org, b, "asset", __import__("uuid").UUID(asset["id"]))
    bundle = b.build(organization_id=str(org), user_role=user.role.value, language="fr",
                     task="analyze", question=None)  # fmt: skip
    gen = ai_svc.stream(db, user, task="analyze", path="/v1/analyze", bundle=bundle, b=b,
                        question=None)  # fmt: skip
    seen = [next(gen)[0], next(gen)[0]]
    assert seen[0] == "start"
    gen.close()  # le client est parti
    for _ in range(60):
        if prov.active == 0:
            break
        time.sleep(0.1)
    assert prov.active == 0 and prov.closed_streams >= 1
    row = db.query(AiRequest).one()
    db.refresh(row)
    assert row.status.value == "error" and row.error_code == "cancelled"
    assert db.query(AiAnalysis).count() == 0
    assert ai_api  # module importé : routes enregistrées
