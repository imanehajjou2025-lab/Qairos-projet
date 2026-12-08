import sys, time, httpx
core, email, pw = sys.argv[1:4]
c = httpx.Client(base_url=core, timeout=120)
tok = lambda e: {"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"email": e, "password": pw}).json()["access_token"]}
admin = tok(email)
e = f"pdf{int(time.time())}@qairos-e2e.ma"
c.post("/api/v1/users", headers=admin, json={"email": e, "full_name": "Lecteur PDF", "password": pw, "role": "rssi"})
h = tok(e)
a = c.post("/api/v1/snapshots", headers=h, json={"label": "avant"}).json()
b = c.post("/api/v1/snapshots", headers=h, json={"label": "apres"}).json()
r = c.get("/api/v1/reports/summary", headers=h, params={"format": "pdf", "before": a["id"], "after": b["id"]})
print(r.status_code, r.headers.get("content-type"), len(r.content), r.content[:8])
sys.exit(0 if r.status_code == 200 and r.content.startswith(b"%PDF") else 1)
