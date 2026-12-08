"""Tue le worker Celery en plein scan, le relance, et vérifie que la tâche aboutit (reprise)."""
import subprocess, sys, time
import httpx

core, email, pw, worker = sys.argv[1:5]
c = httpx.Client(base_url=core, timeout=30)
h = {"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["access_token"]}
sc = c.post("/api/v1/scopes", headers=h, json={"name": "trou", "targets": ["10.255.255.1"]}).json()["id"]
r = c.post("/api/v1/crypto/scan", headers=h, json={"scope_id": sc, "targets": [{"host": "10.255.255.1", "port": 443, "protocol": "tls"}]})
tid = r.json()["task_id"]
for _ in range(30):
    st = c.get(f"/api/v1/tasks/{tid}", headers=h).json()["status"]
    if st == "running":
        break
    time.sleep(1)
print("avant arrêt :", st)
subprocess.run(["docker", "kill", worker], check=True, capture_output=True)
print("worker tué ; statut vu par l'API :", c.get(f"/api/v1/tasks/{tid}", headers=h).json()["status"])
subprocess.run(["docker", "start", worker], check=True, capture_output=True)
t0 = time.time()
while time.time() - t0 < 240:
    t = c.get(f"/api/v1/tasks/{tid}", headers=h).json()
    if t["status"] in ("success", "failure", "failed"):
        print("après reprise :", t["status"], "en", int(time.time() - t0), "s")
        sys.exit(0)
    time.sleep(3)
print("échec : la tâche n'a pas été reprise")
sys.exit(1)
