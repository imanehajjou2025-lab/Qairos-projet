"""P6a — agent scanner : file de jobs approuvés, authentification forte, anti-rejeu, import réel.

Tests d'intégration API + base (sans vrai Kali). Les rapports XML sont SYNTHÉTIQUES (identifiés
comme tels) : ils vérifient la plomberie Core, pas un scan réel.
"""

import hashlib
import secrets
import time
from datetime import UTC, datetime, timedelta

import pytest

from app.config import get_settings
from app.models import Role, ScanJob
from app.services import scanning

API = "/api/v1"

NMAP_SYNTHETIC = """<?xml version="1.0"?>
<nmaprun scanner="nmap" version="7.94">
<host><status state="up"/><address addr="10.0.0.5" addrtype="ipv4"/>
<ports><port protocol="tcp" portid="443"><state state="open"/>
<service name="https" product="nginx" version="1.24.0"/></port></ports></host>
</nmaprun>"""


def agent_h(token, **over):
    h = {"Authorization": f"Bearer {token}", "X-Qairos-Timestamp": str(int(time.time())),
         "X-Qairos-Nonce": secrets.token_hex(16)}  # fmt: skip
    h.update(over)
    return h


@pytest.fixture
def env(client, org_a, login):
    h = {r: login(u) for r, u in org_a.users.items()}
    scope = client.post(f"{API}/scopes", headers=h[Role.ADMIN],
                        json={"name": "Lab", "targets": ["10.0.0.0/24"], "exclusions": ["10.0.0.99"]}).json()  # fmt: skip
    created = client.post(f"{API}/scanner-agents", headers=h[Role.ADMIN],
                          json={"name": "kali-1", "tools": ["nmap_scan", "lynis_audit"]})
    assert created.status_code == 201, created.text
    return {"h": h, "scope": scope["id"], "agent": created.json(), "token": created.json()["token"]}


def request_job(client, env, who=Role.ANALYST, **over):
    body = {"scope_id": env["scope"], "tool": "nmap_scan", "target": "10.0.0.5", "params": {}}
    body.update(over)
    return client.post(f"{API}/scan-jobs", headers=env["h"][who], json=body)


def approved_job(client, env):
    job = request_job(client, env).json()
    r = client.post(f"{API}/scan-jobs/{job['id']}/approve", headers=env["h"][Role.RSSI])
    assert r.status_code == 200, r.text
    return job["id"]


def claim(client, env):
    return client.post(f"{API}/agent/claim", headers=agent_h(env["token"]))


def upload(client, env, job_id, data=NMAP_SYNTHETIC.encode(), sha=None, version="Nmap 7.94"):
    return client.post(f"{API}/agent/jobs/{job_id}/report", headers=agent_h(env["token"]),
                       files={"file": ("r.xml", data)},
                       data={"sha256": sha or hashlib.sha256(data).hexdigest(), "tool_version": version})  # fmt: skip


# --- enregistrement des agents -----------------------------------------------------------------


def test_agent_token_shown_once_and_only_hash_stored(client, env, db):
    from app.models import ScannerAgent

    row = db.query(ScannerAgent).one()
    assert env["token"].startswith("qagt_") and row.token_hash != env["token"]
    assert env["token"] not in repr(row.__dict__)
    listing = client.get(f"{API}/scanner-agents", headers=env["h"][Role.ADMIN]).json()
    assert "token" not in listing[0]


@pytest.mark.parametrize("role", [Role.ANALYST, Role.RSSI, Role.AUDITOR, Role.EXECUTIVE])
def test_only_admin_registers_agents(client, env, role):
    r = client.post(f"{API}/scanner-agents", headers=env["h"][role], json={"name": "x1", "tools": ["nmap_scan"]})
    assert r.status_code == 403


def test_agent_rejects_unknown_tool(client, env):
    r = client.post(f"{API}/scanner-agents", headers=env["h"][Role.ADMIN], json={"name": "k2", "tools": ["bash"]})
    assert r.status_code == 422


# --- demande et approbation --------------------------------------------------------------------


@pytest.mark.parametrize("over", [
    {"target": "10.0.1.5"},  # hors périmètre
    {"target": "10.0.0.99"},  # exclu
    {"target": "10.0.0.0/23"},  # réseau plus large que le périmètre
    {"target": "8.8.8.8"},
    {"tool": "bash"},  # outil hors liste blanche
    {"tool": "nmap_scan", "params": {"extra": "--script=x"}},  # paramètre inconnu
    {"params": {"ports": "80; rm -rf /"}},  # injection
    {"params": {"profile": "exploit"}},
    {"target": "10.0.0.5; id"},
])
def test_job_validation_rejects_dangerous_input(client, env, over):
    assert request_job(client, env, **over).status_code == 422


def test_cidr_inside_scope_is_accepted(client, env):
    assert request_job(client, env, target="10.0.0.0/28").status_code == 201


def test_cidr_overlapping_exclusion_is_refused(client, env):
    assert request_job(client, env, target="10.0.0.64/26").status_code == 422  # contient .99


def test_requester_cannot_approve_own_scan(client, env):
    job = request_job(client, env, who=Role.RSSI).json()  # le RSSI a le droit d'approuver ET de demander
    assert client.post(f"{API}/scan-jobs/{job['id']}/approve", headers=env["h"][Role.RSSI]).status_code == 403
    assert client.post(f"{API}/scan-jobs/{job['id']}/approve", headers=env["h"][Role.ADMIN]).status_code == 200


@pytest.mark.parametrize("role", [Role.ANALYST, Role.AUDITOR, Role.EXECUTIVE])
def test_roles_without_permission_cannot_approve(client, env, role):
    job = request_job(client, env).json()
    assert client.post(f"{API}/scan-jobs/{job['id']}/approve", headers=env["h"][role]).status_code == 403


def test_auditor_cannot_request_scans(client, env):
    assert request_job(client, env, who=Role.AUDITOR).status_code == 403


def test_unapproved_job_is_never_given_to_agent(client, env):
    request_job(client, env)
    assert claim(client, env).status_code == 204


def test_scope_change_after_request_blocks_approval(client, env):
    job = request_job(client, env).json()
    client.patch(f"{API}/scopes/{env['scope']}", headers=env["h"][Role.ADMIN],
               json={"targets": ["10.0.0.0/24"], "exclusions": ["10.0.0.5"]})  # fmt: skip
    r = client.post(f"{API}/scan-jobs/{job['id']}/approve", headers=env["h"][Role.RSSI])
    assert r.status_code == 422


# --- authentification de l'agent ---------------------------------------------------------------


def test_agent_auth_failures(client, env):
    t = env["token"]
    assert client.post(f"{API}/agent/claim").status_code == 401
    assert client.post(f"{API}/agent/claim", headers=agent_h("qagt_faux")).status_code == 401
    assert client.post(f"{API}/agent/claim", headers=agent_h("autre")).status_code == 401
    assert client.post(f"{API}/agent/claim", headers=agent_h(t, **{"X-Qairos-Timestamp": str(int(time.time()) - 3600)})).status_code == 401
    assert client.post(f"{API}/agent/claim", headers=agent_h(t, **{"X-Qairos-Timestamp": "abc"})).status_code == 401
    assert client.post(f"{API}/agent/claim", headers=agent_h(t, **{"X-Qairos-Nonce": "court"})).status_code == 401
    h = agent_h(t)
    del h["X-Qairos-Nonce"]
    assert client.post(f"{API}/agent/claim", headers=h).status_code == 401
    # un jeton utilisateur n'ouvre pas l'API agent
    assert client.post(f"{API}/agent/claim", headers=env["h"][Role.ADMIN]).status_code == 401


def test_replayed_request_is_refused(client, env):
    h = agent_h(env["token"])
    assert client.post(f"{API}/agent/claim", headers=h).status_code == 204
    assert client.post(f"{API}/agent/claim", headers=h).status_code == 401


def test_revoked_agent_is_locked_out_and_job_requeued(client, env):
    jid = approved_job(client, env)
    assert claim(client, env).status_code == 200
    r = client.post(f"{API}/scanner-agents/{env['agent']['id']}/revoke", headers=env["h"][Role.ADMIN])
    assert r.status_code == 200 and r.json()["revoked_at"]
    assert claim(client, env).status_code == 401
    assert client.get(f"{API}/scan-jobs/{jid}", headers=env["h"][Role.ANALYST]).json()["status"] == "approved"


def test_agent_only_receives_its_allowed_tools(client, env):
    request_job(client, env, tool="openscap_scan", params={"profile": "p", "datastream": "ds.xml"})
    j = client.post(f"{API}/scan-jobs", headers=env["h"][Role.ANALYST],
                    json={"scope_id": env["scope"], "tool": "openscap_scan", "target": "10.0.0.5",
                          "params": {"profile": "p", "datastream": "ds.xml"}}).json()  # fmt: skip
    client.post(f"{API}/scan-jobs/{j['id']}/approve", headers=env["h"][Role.RSSI])
    assert claim(client, env).status_code == 204  # l'agent n'a pas openscap_scan


# --- cloisonnement par organisation ------------------------------------------------------------


def test_other_org_cannot_see_or_use_jobs(client, env, org_b, login):
    jid = approved_job(client, env)
    hb = {r: login(u) for r, u in org_b.users.items()}
    assert client.get(f"{API}/scan-jobs/{jid}", headers=hb[Role.ADMIN]).status_code == 404
    assert client.get(f"{API}/scan-jobs", headers=hb[Role.ADMIN]).json() == []
    assert client.post(f"{API}/scan-jobs/{jid}/approve", headers=hb[Role.RSSI]).status_code == 404
    # un agent de l'autre organisation ne reçoit rien et ne peut pas toucher au job
    sc = client.post(f"{API}/scopes", headers=hb[Role.ADMIN], json={"name": "B", "targets": ["10.0.0.0/24"]})
    assert sc.status_code == 201
    other = client.post(f"{API}/scanner-agents", headers=hb[Role.ADMIN], json={"name": "kali-b", "tools": ["nmap_scan"]}).json()
    assert client.post(f"{API}/agent/claim", headers=agent_h(other["token"])).status_code == 204
    assert client.post(f"{API}/agent/jobs/{jid}/heartbeat", headers=agent_h(other["token"])).status_code == 404
    assert upload(client, {"token": other["token"]}, jid).status_code == 404
    # l'agent de A ne peut pas être listé / révoqué par B
    assert client.post(f"{API}/scanner-agents/{env['agent']['id']}/revoke", headers=hb[Role.ADMIN]).status_code == 404


# --- cycle complet -----------------------------------------------------------------------------


def test_full_cycle_report_imported_into_core(client, env, db):
    jid = approved_job(client, env)
    got = claim(client, env)
    assert got.status_code == 200
    payload = got.json()
    assert payload["job_id"] == jid and payload["tool"] == "nmap_scan" and payload["target"] == "10.0.0.5"
    assert payload["scope"]["targets"] == ["10.0.0.0/24"] and "command" not in payload
    assert client.post(f"{API}/agent/jobs/{jid}/heartbeat", headers=agent_h(env["token"])).json() == {"continue": True}
    r = upload(client, env, jid)
    assert r.status_code == 202, r.text
    job = client.get(f"{API}/scan-jobs/{jid}", headers=env["h"][Role.ANALYST]).json()
    assert job["status"] == "done", job
    assert job["tool_version"] == "Nmap 7.94" and job["report_sha256"] and job["import_id"]
    imp = client.get(f"{API}/imports/{job['import_id']}", headers=env["h"][Role.ANALYST]).json()
    assert imp["tool"] == "nmap" and imp["files_ok"] == 1
    obs = client.get(f"{API}/observations", headers=env["h"][Role.ANALYST]).json()
    items = obs["items"] if isinstance(obs, dict) else obs
    assert any(o["source_tool"] == "nmap" and o["target"] == "10.0.0.5" for o in items)
    # historique : l'identité de l'agent est tracée
    log = client.get(f"{API}/audit-log", headers=env["h"][Role.ADMIN], params={"limit": 200}).json()
    entries = log["items"] if isinstance(log, dict) else log
    assert {"scan.requested", "scan.approved", "scan.claimed", "scan.report_received"} <= {e["action"] for e in entries}
    assert imp["campaign"]["label"] == "agent:kali-1"
    # un second rapport pour le même job est refusé
    assert upload(client, env, jid).status_code == 409


def test_report_errors(client, env):
    jid = approved_job(client, env)
    claim(client, env)
    assert upload(client, env, jid, sha="0" * 64).status_code == 400  # empreinte fausse
    assert upload(client, env, jid, data=b"").status_code == 400  # vide
    big = get_settings().scan_report_max_mb * 2**20 + 10
    assert upload(client, env, jid, data=b"x" * big).status_code == 400  # trop volumineux


def test_malformed_and_contradictory_reports_fail_the_job_not_the_core(client, env):
    jid = approved_job(client, env)
    claim(client, env)
    assert upload(client, env, jid, data=b"<pas du xml").status_code == 202
    job = client.get(f"{API}/scan-jobs/{jid}", headers=env["h"][Role.ANALYST]).json()
    assert job["status"] == "failed" and job["error"]
    # rapport dont l'hôte sort du périmètre : refusé à l'import (le Core garde son propre contrôle)
    jid2 = approved_job(client, env)
    claim(client, env)
    out = NMAP_SYNTHETIC.replace("10.0.0.5", "10.9.9.9").encode()
    assert upload(client, env, jid2, data=out).status_code == 202
    job2 = client.get(f"{API}/scan-jobs/{jid2}", headers=env["h"][Role.ANALYST]).json()
    assert job2["status"] == "failed"


def test_agent_cannot_upload_for_job_not_claimed(client, env):
    jid = approved_job(client, env)
    assert upload(client, env, jid).status_code == 404  # pas son job


# --- reprise, bail, annulation -----------------------------------------------------------------


def test_expired_lease_is_requeued_then_abandoned(client, env, db):
    jid = approved_job(client, env)
    for attempt in range(1, get_settings().scan_max_attempts + 1):
        assert claim(client, env).status_code == 200, attempt
        row = db.get(ScanJob, jid)
        db.refresh(row)
        assert row.attempts == attempt
        row.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)  # agent disparu
        db.commit()
    assert claim(client, env).status_code == 204  # réaffectation impossible : abandon
    job = client.get(f"{API}/scan-jobs/{jid}", headers=env["h"][Role.ANALYST]).json()
    assert job["status"] == "failed" and "abandon" in job["error"]


def test_retryable_failure_requeues_and_fatal_one_fails(client, env):
    jid = approved_job(client, env)
    claim(client, env)
    r = client.post(f"{API}/agent/jobs/{jid}/fail", headers=agent_h(env["token"]), json={"error": "réseau", "retryable": True})
    assert r.status_code == 204
    assert client.get(f"{API}/scan-jobs/{jid}", headers=env["h"][Role.ANALYST]).json()["status"] == "approved"
    assert claim(client, env).status_code == 200
    client.post(f"{API}/agent/jobs/{jid}/fail", headers=agent_h(env["token"]), json={"error": "outil absent", "retryable": False})
    job = client.get(f"{API}/scan-jobs/{jid}", headers=env["h"][Role.ANALYST]).json()
    assert job["status"] == "failed" and job["error"] == "outil absent"


def test_cancel_interrupts_running_scan(client, env):
    jid = approved_job(client, env)
    claim(client, env)
    client.post(f"{API}/agent/jobs/{jid}/heartbeat", headers=agent_h(env["token"]))
    assert client.post(f"{API}/scan-jobs/{jid}/cancel", headers=env["h"][Role.ANALYST]).status_code == 200
    assert client.post(f"{API}/agent/jobs/{jid}/heartbeat", headers=agent_h(env["token"])).json() == {"continue": False}
    assert upload(client, env, jid).status_code == 409  # rapport tardif refusé


def test_params_are_strictly_validated_by_schema():
    assert scanning.validate_params("nmap_scan", {"profile": "discovery", "ports": "22,80,8000-8100"})
    with pytest.raises(Exception):  # noqa: B017, PT011
        scanning.validate_params("lynis_audit", {"x": 1})
