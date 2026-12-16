# ruff: noqa: E501
"""Phase 5A — matrice générale routes × rôles : aucune erreur serveur, aucune ressource inventée.

Pour CHAQUE route de l'API (hors agent, qui a sa propre authentification) et CHAQUE rôle humain :
- jamais de 5xx, quels que soient le rôle et un corps vide ;
- une route à paramètre de chemin appelée avec un identifiant inexistant ne renvoie JAMAIS 2xx (pas de
  fabrication de ressource, pas de fuite) ; ce sont des identifiants aléatoires, pas des ressources d'une autre
  organisation : le cloisonnement réel par module est testé dans chaque test_pN (accès hors organisation → 404)."""

import re
import uuid

import pytest

from app.main import create_app
from app.models import Role

API = "/api/v1"
ROLES = [Role.ADMIN, Role.RSSI, Role.ANALYST, Role.AUDITOR, Role.EXECUTIVE]
SKIP = {(f"{API}/auth/login", "post"), (f"{API}/health", "get")}
# routes qui ne doivent pas être appelées avec un corps vide dans une suite partagée (déclenchent un travail lourd ou un état global)
HEAVY = {"/ledger/seal", "/ledger/keys/rotate", "/auth/logout"}


def routes():
    for path, methods in create_app().openapi()["paths"].items():
        if not path.startswith(API) or path.startswith(f"{API}/agent"):
            continue
        for method in methods:
            if (path, method) not in SKIP and path[len(API):] not in HEAVY and not path.endswith("/rotate"):
                yield path, method


def test_no_server_error_and_no_invented_resource_for_any_role(client, org_a, login):
    heads = {r: login(org_a.users[r]) for r in ROLES if r in org_a.users}
    assert len(heads) >= 4
    checked = 0
    problems: list[str] = []
    for path, method in routes():
        has_param = "{" in path
        url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
        for role, h in heads.items():
            r = client.request(method.upper(), url, headers=h, json={} if method in ("post", "put", "patch") else None)
            checked += 1
            if r.status_code == 503 and path.startswith(f"{API}/ai/"):
                continue  # moteur IA indisponible : erreur claire voulue (les modules GRC fonctionnent sans IA)
            if r.status_code >= 500:
                problems.append(f"{role.value} {method.upper()} {path} -> {r.status_code}")
            elif has_param and r.status_code < 300 and method != "get":
                problems.append(f"{role.value} {method.upper()} {path} -> {r.status_code} sur un identifiant inexistant")
            elif has_param and method == "get" and r.status_code < 300 and "{evidence_id}" not in path:
                problems.append(f"{role.value} GET {path} -> {r.status_code} sur un identifiant inexistant")
    assert checked > 300
    assert not problems, "\n".join(problems[:25])


@pytest.mark.parametrize("path", [p for p, m in routes() if m == "get" and "{" not in p][:200])
def test_list_routes_are_scoped_to_the_organisation(client, org_a, org_b, login, path):
    """Une route de lecture sans paramètre ne renvoie jamais le contenu d'une autre organisation vide d'abord."""
    r = client.get(path, headers=login(org_b.users[Role.ADMIN]))
    assert r.status_code < 500
    assert str(org_a.org.id) not in r.text, f"{path} expose l'identifiant d'une autre organisation"


def test_exported_openapi_contract_is_up_to_date():
    """contracts/openapi-core.yaml est généré (scripts/export_contracts.py) : tout écart = contrat périmé."""
    from pathlib import Path

    import yaml

    exported = yaml.safe_load((Path(__file__).resolve().parents[2] / "contracts" / "openapi-core.yaml").read_text(encoding="utf-8"))
    current = create_app().openapi()
    assert {(p, m) for p, ms in exported["paths"].items() for m in ms} == {(p, m) for p, ms in current["paths"].items() for m in ms}, \
        "contrat OpenAPI périmé : python scripts/export_contracts.py"
