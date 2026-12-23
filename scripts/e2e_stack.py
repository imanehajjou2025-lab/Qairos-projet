"""Scénario de bout en bout contre la pile Docker réelle (core + worker Celery + ai + labs).

Usage : python scripts/e2e_stack.py --core http://localhost:8100 --admin admin@qairos-e2e.ma --password ...
Chaque étape affiche OK/ÉCHEC ; code de sortie ≠ 0 si une étape échoue.
"""

import argparse
import json
import sys
import time

import httpx

FAILS: list[str] = []


def check(name: str, cond: bool, detail: object = "") -> None:
    print(("OK    " if cond else "ECHEC ") + name + (f"  {detail}" if not cond else ""))
    if not cond:
        FAILS.append(name)


def wait_task(c: httpx.Client, h: dict, task_id: str, timeout: int = 180) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        t = c.get(f"/api/v1/tasks/{task_id}", headers=h).json()
        if t["status"] in ("success", "failed"):
            return t
        time.sleep(1)
    return {"status": "timeout"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--core", default="http://localhost:8100")
    ap.add_argument("--admin", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--targets", nargs="*", default=["lab-legacy", "lab-pqc"])
    a = ap.parse_args()
    c = httpx.Client(base_url=a.core, timeout=60)

    def login(email: str, pw: str) -> dict:
        r = c.post("/api/v1/auth/login", json={"email": email, "password": pw})
        r.raise_for_status()
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    admin = login(a.admin, a.password)
    check("santé du Core", c.get("/health").json()["checks"]["database"] == "ok")
    users = {}
    for role in ("rssi", "analyst", "auditor"):
        email = f"{role}.{int(time.time())}@qairos-e2e.ma"
        r = c.post("/api/v1/users", headers=admin, json={
            "email": email, "full_name": role, "password": a.password, "role": role})
        check(f"création utilisateur {role}", r.status_code == 201, r.text)
        users[role] = login(email, a.password)
    rssi, analyst, auditor = users["rssi"], users["analyst"], users["auditor"]

    scope = c.post("/api/v1/scopes", headers=admin, json={"name": f"Labs-{int(time.time())}", "targets": a.targets})
    check("périmètre créé", scope.status_code == 201, scope.text)
    scope_id = scope.json()["id"]
    svc = c.post("/api/v1/services", headers=analyst, json={
        "name": f"Dossier patient {int(time.time())}", "dgssi_level": 4, "confidentiality_years": 25}).json()
    asset_ids = {}
    for name in a.targets:
        r = c.post("/api/v1/assets", headers=analyst, json={
            "name": f"{name}-{int(time.time())}", "type": "network", "hostname": name, "criticality": 4,
            "internet_exposed": True})
        check(f"actif {name}", r.status_code == 201, r.text)
        asset_ids[name] = r.json()["id"]
        c.post(f"/api/v1/services/{svc['id']}/assets", headers=analyst,
               json={"asset_id": asset_ids[name]})

    # --- scan cryptographique réel exécuté par le worker Celery (tâche asynchrone)
    targets = [{"host": h, "port": 443, "protocol": "tls"} for h in a.targets]
    r = c.post("/api/v1/crypto/scan", headers=analyst, json={"scope_id": scope_id, "targets": targets})
    check("scan accepté (202)", r.status_code == 202, r.text)
    t = wait_task(c, analyst, r.json().get("task_id") or r.json()["id"])
    check("scan terminé par le worker", t["status"] == "success", t)
    crypto = c.get("/api/v1/crypto/assets", headers=analyst).json()
    legacy = [x for x in crypto if x.get("target") == "lab-legacy"]
    pqc = [x for x in crypto if x.get("target") == "lab-pqc"]
    check("lab-legacy : cryptographie vulnérable détectée",
          any(x["quantum_vulnerable"] for x in legacy), legacy[:1])
    check("lab-pqc : TLS hybride détecté", any(x["pqc_status"] == "hybrid" for x in pqc), pqc[:1])
    cbom = c.get("/api/v1/crypto/cbom", headers=analyst)
    check("CBOM CycloneDX 1.6", cbom.status_code == 200 and cbom.json().get("specVersion") == "1.6")

    # --- Q-CLOCK asynchrone via le worker
    r = c.post("/api/v1/quantum/assess", headers=analyst)
    check("évaluation Q-CLOCK acceptée", r.status_code == 202, r.text)
    t = wait_task(c, analyst, r.json().get("task_id") or r.json()["id"])
    check("Q-CLOCK terminé par le worker", t["status"] == "success", t)
    clock = c.get(f"/api/v1/quantum/clock/{asset_ids['lab-legacy']}", headers=analyst)
    check("horloge du lab-legacy en retard (X=25 ans)",
          clock.status_code == 200 and clock.json()["late"], clock.text)

    # --- registre signé ML-DSA
    ev = c.post("/api/v1/evidence", headers=analyst, data={"title": "Rapport e2e"},
                files={"file": ("rapport.txt", b"preuve e2e", "text/plain")})
    check("preuve déposée", ev.status_code == 201, ev.text)
    seal = c.post("/api/v1/ledger/seal", headers=rssi)
    check("bloc scellé", seal.status_code == 201, seal.text)
    ver = c.get("/api/v1/ledger/verify", headers=auditor).json()
    check("registre vérifié", ver.get("ok") is True, ver)

    # --- IA (service réel, fournisseur de la pile) : brouillon + flux
    st = c.get("/api/v1/ai/status", headers=analyst).json()
    check("service IA joignable", st.get("reachable") is True, st)
    r = c.post("/api/v1/ai/analyze", headers=analyst, json={
        "type": "asset", "id": asset_ids["lab-legacy"]}, timeout=900)
    check("analyse IA = brouillon", r.status_code == 201 and r.json()["status"] == "draft", r.text)
    with c.stream("POST", "/api/v1/ai/analyze/stream", headers=analyst, timeout=900,
                  json={"type": "asset", "id": asset_ids["lab-legacy"]}) as s:
        names = [ln[7:] for ln in s.iter_lines() if ln.startswith("event:")]
    check("flux SSE : start … result", names[:1] == ["start"] and names[-1:] == ["result"], names)
    r = c.post("/api/v1/ai/migration-plan", headers=analyst, json={}, timeout=900)
    check("plan de migration (brouillon validé par le Core)",
          r.status_code == 201 and r.json()["status"] == "draft", r.text)
    if r.status_code == 201:
        check("l'analyste ne peut pas approuver le plan",
              c.post(f"/api/v1/ai/migration-plans/{r.json()['id']}/approve", headers=analyst,
                     json={}).status_code == 403)

    print(json.dumps({"echecs": FAILS}, ensure_ascii=False))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
