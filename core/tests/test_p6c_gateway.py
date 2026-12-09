"""La passerelle des agents n'expose que /api/v1/agent et /health."""

from fastapi.testclient import TestClient

from app.agent_gateway import app


def test_only_agent_routes_and_health():
    paths = {getattr(r, "path", "") for r in app.routes}
    assert not any(p.startswith("/api/v1/") and not p.startswith("/api/v1/agent") for p in paths), paths
    c = TestClient(app)
    assert c.get("/health").status_code == 200
    for p in ("/api/v1/users", "/api/v1/auth/login", "/api/v1/scan-jobs", "/docs", "/openapi.json"):
        assert c.get(p).status_code in (404, 405), p
    assert c.post("/api/v1/agent/claim").status_code in (401, 403, 422)  # exige l'authentification agent
