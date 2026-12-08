"""Vérifie sur la pile Docker que les ancrages Git ont été publiés par le beat Celery."""
import json, sys, time
import httpx

core, email, pw = sys.argv[1:4]
c = httpx.Client(base_url=core, timeout=60)
login = lambda e: {"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"email": e, "password": pw}).json()["access_token"]}
admin = login(email)
e = f"verif{int(time.time())}@qairos-e2e.ma"
r = c.post("/api/v1/users", headers=admin, json={"email": e, "full_name": "Verificateur", "password": pw, "role": "rssi"}); print("création rssi:", r.status_code, r.text[:200])
h = login(e)
for _ in range(30):
    anchors = c.get("/api/v1/ledger/anchors", headers=h).json()
    if anchors and all(a["status"] == "anchored" for a in anchors):
        break
    time.sleep(5)
print("ancrages :", [(a["kind"], a["status"]) for a in anchors])
v = c.get("/api/v1/ledger/verify", headers=h, params={"external": True}).json()
print("verify external ok:", v["ok"], "| anchored_blocks:", v["external"]["anchored_blocks"], "| alerts:", v["external"]["alerts"], "| warnings:", v["warnings"])
json.dump(c.get("/api/v1/ledger/export", headers=h).json(), open(sys.argv[4], "w"))
sys.exit(0 if v["ok"] and v["external"]["anchored_blocks"] >= 1 else 1)
