"""Scénario de démo n°7 : migration de lab-legacy vers TLS hybride, nouveau scan, horloge mise à jour."""
import os, subprocess, sys, time
import httpx

core, email, pw, compose_prefix = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
c = httpx.Client(base_url=core, timeout=60)
h = {"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["access_token"]}


def wait(tid):
    for _ in range(180):
        t = c.get(f"/api/v1/tasks/{tid}", headers=h).json()
        if t["status"] in ("success", "failure", "failed"):
            return t["status"]
        time.sleep(1)


scope = c.get("/api/v1/scopes", headers=h).json()[0]["id"]
asset = next(a for a in c.get("/api/v1/assets", headers=h).json() if a["name"] == "lab-legacy")


def state(label):
    p = c.get(f"/api/v1/quantum/clock/{asset['id']}", headers=h).json()
    cr = [x for x in c.get("/api/v1/crypto/assets", headers=h).json() if x["target"] == "lab-legacy"]
    print(label, "| p_exposure:", p.get("p_exposure"), "| late:", p.get("late"),
          "| crypto:", sorted({(x["algorithm"], x["pqc_status"]) for x in cr}))
    return p


before = state("AVANT")
env = {**os.environ, "LAB_LEGACY_MODE": "pqc"}
subprocess.run(compose_prefix + ["up", "-d", "--force-recreate", "lab-legacy"], env=env, check=True, capture_output=True)
time.sleep(8)
r = c.post("/api/v1/crypto/scan", headers=h, json={"scope_id": scope, "targets": [{"host": "lab-legacy", "port": 443, "protocol": "tls"}]})
print("rescan :", wait(r.json()["task_id"]))
r = c.post("/api/v1/quantum/assess", headers=h)
print("assess :", wait(r.json().get("task_id") or r.json()["id"]))
after = state("APRÈS")
ok = (after.get("p_exposure") or 0) < (before.get("p_exposure") or 1) or not after.get("late")
print("RISQUE EN BAISSE :", ok)
sys.exit(0 if ok else 1)
