"""Phase 3E — Q-CONTROL : workflow, vérification indépendante, séparation des tâches, audits."""

import io
from datetime import UTC, date, datetime, timedelta

import pytest

from app.models import Role, SodRule

API = "/api/v1"


def _h(login, org, role):
    return login(org.users[role])


@pytest.fixture
def env(client, org_a, login):
    """RSSI (assigne), analyste (responsable), auditeur (vérifie), un second auditeur-like = admin."""
    return {
        "rssi": _h(login, org_a, Role.RSSI),
        "analyst": _h(login, org_a, Role.ANALYST),
        "auditor": _h(login, org_a, Role.AUDITOR),
        "exec": _h(login, org_a, Role.EXECUTIVE),
        "owner_id": str(org_a.users[Role.ANALYST].id),
    }


def _new(client, env, title="Corriger SSH"):
    r = client.post(f"{API}/remediations", headers=env["analyst"], json={"title": title})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _evidence(client, h, rid, content=b"preuve de correction"):
    ev = client.post(
        f"{API}/evidence", headers=h, files={"file": ("p.txt", io.BytesIO(content), "text/plain")}
    ).json()
    r = client.post(
        f"{API}/evidence/{ev['id']}/links",
        headers=h,
        json={"entity_type": "remediation", "entity_id": rid},
    )
    assert r.status_code == 201, r.text
    return ev


def _to_awaiting(client, env, rid, evidence_by="analyst"):
    due = (date.today() + timedelta(days=10)).isoformat()
    assert (
        client.post(
            f"{API}/remediations/{rid}/assign",
            headers=env["rssi"],
            json={"owner_id": env["owner_id"], "due_date": due},
        ).status_code
        == 200
    )
    _evidence(client, env[evidence_by], rid)
    r = client.post(
        f"{API}/remediations/{rid}/submit",
        headers=env["analyst"],
        json={"note": "Configuration corrigée"},
    )
    assert r.status_code == 200, r.text


def test_full_happy_path_with_independent_verification(client, env):
    rid = _new(client, env)
    _to_awaiting(client, env, rid)
    v = client.post(
        f"{API}/remediations/{rid}/verify", headers=env["auditor"], json={"method": "evidence"}
    )
    assert v.status_code == 200 and v.json()["status"] == "verified"
    c = client.post(f"{API}/remediations/{rid}/close", headers=env["rssi"])
    assert c.status_code == 200 and c.json()["status"] == "closed"
    actions = [
        e["action"]
        for e in client.get(f"{API}/remediations/{rid}/events", headers=env["rssi"]).json()
    ]
    assert actions == ["create", "assign", "submit", "verify", "close"]


def test_invalid_transitions_are_refused(client, env):
    rid = _new(client, env)
    for path, who, body in (
        ("submit", "analyst", {"note": "pas encore assignée"}),
        ("verify", "auditor", {"method": "evidence"}),
        ("close", "rssi", None),
    ):
        r = client.post(f"{API}/remediations/{rid}/{path}", headers=env[who], json=body)
        assert r.status_code in (409, 403), (path, r.status_code)
    assert client.post(f"{API}/remediations/{rid}/close", headers=env["rssi"]).status_code == 409


def test_only_owner_submits_and_verifier_is_not_owner(client, env, org_a, login):
    rid = _new(client, env)
    due = (date.today() + timedelta(days=5)).isoformat()
    client.post(
        f"{API}/remediations/{rid}/assign",
        headers=env["rssi"],
        json={"owner_id": env["owner_id"], "due_date": due},
    )
    # Un autre analyste (le RSSI n'a pas `submit` ; l'admin non plus) ne peut pas soumettre à la place du responsable.
    assert (
        client.post(
            f"{API}/remediations/{rid}/submit", headers=env["rssi"], json={"note": "à la place de"}
        ).status_code
        == 403
    )
    _evidence(client, env["analyst"], rid)
    client.post(
        f"{API}/remediations/{rid}/submit",
        headers=env["analyst"],
        json={"note": "fait par le responsable"},
    )
    # Le responsable ne vérifie jamais sa propre correction, même avec la permission.
    from app.services import rbac  # noqa: F401

    assert (
        client.post(
            f"{API}/remediations/{rid}/verify", headers=env["analyst"], json={"method": "evidence"}
        ).status_code
        == 403
    )


def test_verify_requires_valid_evidence_not_from_verifier(client, env):
    rid = _new(client, env)
    due = (date.today() + timedelta(days=5)).isoformat()
    client.post(
        f"{API}/remediations/{rid}/assign",
        headers=env["rssi"],
        json={"owner_id": env["owner_id"], "due_date": due},
    )
    client.post(
        f"{API}/remediations/{rid}/submit", headers=env["analyst"], json={"note": "sans preuve ici"}
    )
    no_ev = client.post(
        f"{API}/remediations/{rid}/verify", headers=env["auditor"], json={"method": "evidence"}
    )
    assert no_ev.status_code == 409 and "preuve" in no_ev.json()["detail"]
    _evidence(client, env["auditor"], rid, b"deposee par le verificateur")
    own = client.post(
        f"{API}/remediations/{rid}/verify", headers=env["auditor"], json={"method": "evidence"}
    )
    assert own.status_code == 403 and "evidence-depositor" in own.json()["detail"]


def test_reject_returns_to_treatment_and_closure_needs_other_user(client, env):
    rid = _new(client, env)
    _to_awaiting(client, env, rid)
    assert (
        client.post(
            f"{API}/remediations/{rid}/reject",
            headers=env["auditor"],
            json={"note": "preuve insuffisante"},
        ).json()["status"]
        == "in_treatment"
    )
    client.post(
        f"{API}/remediations/{rid}/submit",
        headers=env["analyst"],
        json={"note": "second essai fait"},
    )
    client.post(
        f"{API}/remediations/{rid}/verify", headers=env["auditor"], json={"method": "evidence"}
    )
    assert (
        client.post(f"{API}/remediations/{rid}/close", headers=env["analyst"]).status_code == 403
    )  # pas la permission
    assert client.post(f"{API}/remediations/{rid}/close", headers=env["auditor"]).status_code == 200


def test_entity_sod_rule_blocks_same_person_cumulating_actions(client, env, org_a, login, db):
    """Un utilisateur additionnel (rôle auditeur) qui a assigné ne peut pas vérifier la même remédiation."""
    rid = _new(client, env)
    # Le RSSI assigne ; on lui donne par erreur la permission de vérifier via un rôle additionnel.
    admin = _h(login, org_a, Role.ADMIN)
    auditor_role = next(
        r["id"] for r in client.get(f"{API}/roles", headers=admin).json() if r["code"] == "auditor"
    )
    client.put(
        f"{API}/users/{org_a.users[Role.RSSI].id}/roles",
        headers=admin,
        json={"role_ids": [auditor_role]},
    )
    _to_awaiting(client, env, rid)  # assignation faite par le RSSI
    r = client.post(
        f"{API}/remediations/{rid}/verify", headers=env["rssi"], json={"method": "evidence"}
    )
    assert r.status_code == 403 and "entity-assign-verify" in r.json()["detail"]
    # Règle désactivable par la gouvernance (flexibilité) : alors l'action devient possible.
    db.query(SodRule).filter_by(org_id=org_a.org.id, code="entity-assign-verify").update(
        {"active": False}
    )
    db.commit()
    assert (
        client.post(
            f"{API}/remediations/{rid}/verify", headers=env["rssi"], json={"method": "evidence"}
        ).status_code
        == 200
    )


def test_risk_acceptance_needs_expiry_human_and_expires(client, env, db):
    rid = _new(client, env)
    soon = (date.today() + timedelta(days=30)).isoformat()
    assert (
        client.post(
            f"{API}/remediations/{rid}/accept-risk",
            headers=env["analyst"],
            json={"justification": "toléré", "expires_on": soon},
        ).status_code
        == 403
    )
    past = (date.today() - timedelta(days=1)).isoformat()
    assert (
        client.post(
            f"{API}/remediations/{rid}/accept-risk",
            headers=env["exec"],
            json={"justification": "toléré ici", "expires_on": past},
        ).status_code
        == 400
    )
    ok = client.post(
        f"{API}/remediations/{rid}/accept-risk",
        headers=env["exec"],
        json={"justification": "toléré par la direction", "expires_on": soon},
    )
    assert ok.status_code == 200 and ok.json()["status"] == "risk_accepted"
    from app.models import Remediation

    db.query(Remediation).filter_by(id=rid).update(
        {"accepted_until": date.today() - timedelta(days=1)}
    )
    db.commit()
    listed = client.get(f"{API}/remediations", headers=env["rssi"]).json()
    assert listed[0]["status"] == "applicable"  # l'acceptation échue est retombée


def test_overdue_is_derived_and_reopen_counts(client, env, db):
    rid = _new(client, env)
    _to_awaiting(client, env, rid)
    from app.models import Remediation

    db.query(Remediation).filter_by(id=rid).update({"due_date": date.today() - timedelta(days=2)})
    db.commit()
    got = client.get(f"{API}/remediations/{rid}", headers=env["rssi"]).json()
    assert got["status"] == "awaiting_validation" and got["effective_status"] == "overdue"
    assert [
        r["id"]
        for r in client.get(
            f"{API}/remediations", headers=env["rssi"], params={"overdue": True}
        ).json()
    ] == [rid]
    client.post(
        f"{API}/remediations/{rid}/verify", headers=env["auditor"], json={"method": "evidence"}
    )
    client.post(f"{API}/remediations/{rid}/close", headers=env["rssi"])
    re = client.post(
        f"{API}/remediations/{rid}/reopen",
        headers=env["auditor"],
        json={"note": "le problème est revenu"},
    )
    assert re.json()["status"] == "in_treatment" and re.json()["reopen_count"] == 1


def test_closing_marks_linked_finding_remediated_and_rescan_verification(
    client, org_a, login, env, db
):
    from app.models import Observation, TechnicalFinding

    admin = _h(login, org_a, Role.ADMIN)
    scope = client.post(
        f"{API}/scopes", headers=admin, json={"name": "S1", "targets": ["10.0.0.0/24"]}
    ).json()["id"]
    obs = {
        "source_tool": "trivy",
        "connector_version": "1",
        "type": "vulnerability",
        "target": "10.0.0.5",
        "identifier": "CVE-2030-9:pkg",
        "severity": "high",
        "normalized": {"cves": ["CVE-2030-9"], "evidence": "package-manager"},
    }
    client.post(
        f"{API}/observations",
        headers=env["analyst"],
        json={"scope_id": scope, "observations": [obs]},
    )
    client.post(f"{API}/findings/evaluate", headers=env["analyst"])
    finding = client.get(f"{API}/findings", headers=env["analyst"]).json()[0]
    rid = client.post(
        f"{API}/remediations",
        headers=env["analyst"],
        json={"title": "Patch CVE", "finding_id": finding["id"]},
    ).json()["id"]
    due = (date.today() + timedelta(days=5)).isoformat()
    client.post(
        f"{API}/remediations/{rid}/assign",
        headers=env["rssi"],
        json={"owner_id": env["owner_id"], "due_date": due},
    )
    client.post(
        f"{API}/remediations/{rid}/submit",
        headers=env["analyst"],
        json={"note": "paquet mis à jour"},
    )
    # Pas de nouveau scan : la vérification par rescan est refusée.
    assert (
        client.post(
            f"{API}/remediations/{rid}/verify", headers=env["auditor"], json={"method": "rescan"}
        ).status_code
        == 409
    )
    # Un nouveau scan de la cible, postérieur, qui ne revoit plus la CVE.
    db.query(TechnicalFinding).update({"last_seen": datetime.now(UTC) - timedelta(hours=1)})
    db.query(Observation).delete()
    db.commit()
    client.post(
        f"{API}/observations",
        headers=env["analyst"],
        json={
            "scope_id": scope,
            "observations": [
                {
                    "source_tool": "trivy",
                    "connector_version": "1",
                    "type": "software",
                    "target": "10.0.0.5",
                    "identifier": "pkg",
                    "severity": "info",
                }
            ],
        },
    )
    assert (
        client.post(
            f"{API}/remediations/{rid}/verify", headers=env["auditor"], json={"method": "rescan"}
        ).status_code
        == 200
    )
    client.post(f"{API}/remediations/{rid}/close", headers=env["rssi"])
    assert (
        client.get(f"{API}/findings/{finding['id']}", headers=env["analyst"]).json()["status"]
        == "remediated"
    )


def test_remediation_isolation_roles_and_ai(client, env, org_a, org_b, login):
    rid = _new(client, env)
    b = _h(login, org_b, Role.RSSI)
    assert client.get(f"{API}/remediations/{rid}", headers=b).status_code == 404
    assert client.get(f"{API}/remediations", headers=b).json() == []
    assert (
        client.post(
            f"{API}/remediations/{rid}/assign",
            headers=b,
            json={"owner_id": env["owner_id"], "due_date": date.today().isoformat()},
        ).status_code
        == 404
    )
    other = str(org_b.users[Role.ANALYST].id)
    r = client.post(
        f"{API}/remediations/{rid}/assign",
        headers=env["rssi"],
        json={"owner_id": other, "due_date": (date.today() + timedelta(days=3)).isoformat()},
    )
    assert r.status_code == 400  # responsable d'une autre organisation
    admin = _h(login, org_a, Role.ADMIN)
    uid = client.post(
        f"{API}/users",
        headers=admin,
        json={"email": "ia@a.ma", "full_name": "IA", "role": "ai_service"},
    ).json()["id"]
    tok = {
        "Authorization": "Bearer "
        + client.post(f"{API}/users/{uid}/service-token", headers=admin, json={"days": 1}).json()[
            "access_token"
        ]
    }
    for path, body in (
        ("verify", {"method": "evidence"}),
        ("close", None),
        ("accept-risk", {"justification": "ok ok", "expires_on": "2030-01-01"}),
    ):
        assert (
            client.post(f"{API}/remediations/{rid}/{path}", headers=tok, json=body).status_code
            == 403
        )
    assert (
        client.post(
            f"{API}/remediations/{rid}/assign",
            headers=env["rssi"],
            json={"owner_id": uid, "due_date": date.today().isoformat()},
        ).status_code
        == 400
    )


# --- Audits ----------------------------------------------------------------------------


def test_audit_lifecycle_and_template(client, env):
    a = env["auditor"]
    m = client.post(
        f"{API}/audits",
        headers=a,
        json={"name": "Préparation PQC", "template": "pqc_readiness", "campaign": "initial"},
    )
    assert m.status_code == 201, m.text
    mid = m.json()["id"]
    tests = client.get(f"{API}/audits/{mid}/tests", headers=a).json()
    assert len(tests) == 5 and all(t["result"] == "pending" for t in tests)
    assert client.post(f"{API}/audits/{mid}/complete", headers=a).status_code == 409  # pas démarrée
    client.post(f"{API}/audits/{mid}/start", headers=a)
    assert (
        client.post(f"{API}/audits/{mid}/complete", headers=a).status_code == 409
    )  # tests en attente
    assert (
        client.patch(
            f"{API}/audits/{mid}/tests/{tests[0]['id']}", headers=a, json={"result": "fail"}
        ).status_code
        == 422
    )
    for i, t in enumerate(tests):
        body = {"result": "fail", "notes": "écart constaté"} if i == 0 else {"result": "pass"}
        assert (
            client.patch(f"{API}/audits/{mid}/tests/{t['id']}", headers=a, json=body).status_code
            == 200
        )
    f = client.post(
        f"{API}/audits/{mid}/findings",
        headers=a,
        json={"title": "CBOM absent", "severity": "high", "test_id": tests[0]["id"]},
    )
    assert f.status_code == 201, f.text
    done = client.post(f"{API}/audits/{mid}/complete", headers=a)
    assert done.status_code == 200 and done.json()["status"] == "completed"
    assert (
        client.post(
            f"{API}/audits/{mid}/findings",
            headers=a,
            json={"title": "Trop tard", "severity": "low"},
        ).status_code
        == 409
    )
    rem = client.post(f"{API}/audits/{mid}/findings/{f.json()['id']}/remediation", headers=a)
    assert rem.status_code == 201 and rem.json()["status"] == "applicable"


def test_audit_compare_initial_vs_final(client, env):
    a = env["auditor"]

    def mission(name, campaign, titles):
        mid = client.post(
            f"{API}/audits", headers=a, json={"name": name, "campaign": campaign}
        ).json()["id"]
        for t in titles:
            client.post(
                f"{API}/audits/{mid}/findings", headers=a, json={"title": t, "severity": "medium"}
            )
        return mid

    i = mission(
        "Audit initial", "initial", ["SSH root actif", "Pas de TLS 1.3", "Mots de passe faibles"]
    )
    f = mission("Audit final", "final", ["Mots de passe faibles", "Nouveau constat"])
    c = client.get(
        f"{API}/audits/compare", headers=a, params={"initial_id": i, "final_id": f}
    ).json()
    assert (
        c["resolved"] == ["Pas de TLS 1.3", "SSH root actif"]
        and c["persistent"] == ["Mots de passe faibles"]
        and c["new"] == ["Nouveau constat"]
    )


def test_audit_roles_and_isolation(client, env, org_b, login):
    mid = client.post(f"{API}/audits", headers=env["auditor"], json={"name": "Audit A"}).json()[
        "id"
    ]
    assert (
        client.post(f"{API}/audits", headers=env["analyst"], json={"name": "Audit X"}).status_code
        == 403
    )
    assert client.get(f"{API}/audits/{mid}", headers=env["rssi"]).status_code == 200  # lecture
    b = _h(login, org_b, Role.AUDITOR)
    assert client.get(f"{API}/audits/{mid}", headers=b).status_code == 404
    assert client.get(f"{API}/audits", headers=b).json() == []
    assert (
        client.post(
            f"{API}/audits/{mid}/tests", headers=b, json={"criterion": "critère"}
        ).status_code
        == 404
    )

def test_assignees_are_listed_without_user_management_right(client, env):
    """Le RSSI affecte sans `users.manage` : seuls ceux qui peuvent soumettre sont proposés, sans e-mail."""
    r = client.get(f"{API}/remediations/assignees", headers=env["rssi"])
    assert r.status_code == 200, r.text
    assert [u["id"] for u in r.json()] == [env["owner_id"]]
    assert set(r.json()[0]) == {"id", "full_name", "role"}
    assert client.get(f"{API}/remediations/assignees", headers=env["analyst"]).status_code == 403
