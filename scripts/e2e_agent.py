"""Exercice RÉEL de l'agent de scan sur la pile Docker : Core réel (API + worker), agent exécuté dans un conteneur Linux
avec NMAP RÉEL, cible = conteneur lab-legacy. Étapes : job → refus sans approbation → approbation par un AUTRE utilisateur →
exécution → rapport → import → observations rattachées. Réseau Docker, HTTP (test local seulement : en production HTTPS).
N'utilise PAS une VM Kali : openvas/lynis/openscap ne sont donc pas couverts ici.
Usage : python scripts/e2e_agent.py [--core http://localhost:8100] [--lab qairos-e2e-lab-legacy-1] [--network qairos-e2e_default]"""
import argparse, secrets, subprocess, sys, time
import httpx

ap = argparse.ArgumentParser(); ap.add_argument("--core", default="http://localhost:8100"); ap.add_argument("--container", default="qairos-e2e-core-1")
ap.add_argument("--lab", default="qairos-e2e-lab-legacy-1"); ap.add_argument("--network", default="qairos-e2e_default"); ap.add_argument("--image", default="qairos-agent-test")
a = ap.parse_args()
FAILS = []
def check(n, c, d=""):
    print(("OK    " if c else "ECHEC ") + n + (f"  {d}" if not c else "")); (FAILS.append(n) if not c else None)

ip = subprocess.run(["docker", "inspect", a.lab, "--format", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"], capture_output=True, text=True, check=False).stdout.strip()
check("IP du lab", bool(ip), ip)
slug = f"agent{int(time.time())}"; pw = secrets.token_urlsafe(18) + "Aa1!"; email = f"admin@{slug}.ma"
r = subprocess.run(["docker", "exec", "-e", f"QAIROS_ADMIN_PASSWORD={pw}", a.container, "python", "-m", "app.cli", "create-org", "--name", slug, "--slug", slug,
                    "--admin-email", email, "--admin-name", "Admin"], capture_output=True, text=True, check=False)
check("organisation", r.returncode == 0, r.stderr[:200])
c = httpx.Client(base_url=a.core, timeout=60)
def login(e): return {"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"email": e, "password": pw}).json()["access_token"]}
admin = login(email)
r = c.post("/api/v1/users", headers=admin, json={"email": f"rssi@{slug}.ma", "full_name": "Rssi", "password": pw, "role": "rssi"}); check("rssi créé", r.status_code == 201, r.text[:150])
rssi = login(f"rssi@{slug}.ma")
scope = c.post("/api/v1/scopes", headers=admin, json={"name": "Lab", "targets": [ip]}).json()
asset = c.post("/api/v1/assets", headers=admin, json={"name": "lab-legacy", "type": "network", "hostname": "lab-legacy", "ip": ip, "criticality": 3}).json()
ag = c.post("/api/v1/scanner-agents", headers=admin, json={"name": "agent-test-linux", "tools": ["nmap_scan"]}); check("agent enregistré", ag.status_code == 201, ag.text[:200])
token = ag.json()["token"]
job = c.post("/api/v1/scan-jobs", headers=admin, json={"scope_id": scope["id"], "tool": "nmap_scan", "target": ip, "params": {"ports": "22,80,443,8080"}})
check("job créé (en attente d'approbation)", job.status_code == 201 and job.json()["status"] in ("pending_approval", "pending"), job.text[:200])
jid = job.json()["id"]

def run_agent():
    sh = ("umask 077; printf '%s' \"$AGENT_TOKEN\" > /tmp/tok; chmod 600 /tmp/tok; mkdir -p /tmp/work; "
          f"printf 'core_url=\"http://core:8000\"\ntoken_file=\"/tmp/tok\"\nallowed_targets=[\"{ip}/32\"]\nallow_insecure_http=true\nenabled_tools=[\"nmap_scan\"]\n' > /tmp/a.toml; "
          "python -m qairos_scanner_agent.cli --config /tmp/a.toml --once")
    return subprocess.run(["docker", "run", "--rm", "--network", a.network, "-e", f"AGENT_TOKEN={token}", a.image, "sh", "-c", sh], capture_output=True, text=True, check=False, timeout=600)

p = run_agent(); st = c.get(f"/api/v1/scan-jobs/{jid}", headers=admin).json()["status"]
check("sans approbation : aucun scan exécuté", st in ("pending_approval", "pending"), st)
r = c.post(f"/api/v1/scan-jobs/{jid}/approve", headers=admin); check("auto-approbation refusée (séparation des tâches)", r.status_code in (403, 409), r.status_code)
r = c.post(f"/api/v1/scan-jobs/{jid}/approve", headers=rssi); check("approbation par le RSSI", r.status_code == 200, r.text[:200])
p = run_agent(); print("   agent :", (p.stdout + p.stderr).strip().replace("\n", " | ")[-300:])
for _ in range(120):
    j = c.get(f"/api/v1/scan-jobs/{jid}", headers=admin).json()
    if j["status"] in ("done", "completed", "imported", "failed"): break
    time.sleep(2)
print("   job :", j["status"], j.get("error") or "")
check("job terminé", j["status"] in ("done", "completed", "imported"), j["status"])
time.sleep(5)
obs = c.get("/api/v1/observations", headers=admin, params={"limit": 200}).json(); obs = obs.get("items", obs) if isinstance(obs, dict) else obs
nm = [o for o in obs if o["source_tool"] == "nmap"]
print("   observations nmap :", sorted({(o["port"], o["identifier"][:40]) for o in nm})[:8])
check("observations nmap importées", len(nm) >= 1)
check("rattachées à l'actif lab-legacy", bool(nm) and all(any(m.get("asset_id") == asset["id"] for m in o["matches"]) for o in nm))
r = c.post("/api/v1/scan-jobs", headers=admin, json={"scope_id": scope["id"], "tool": "nmap_scan", "target": "8.8.8.8"}); check("cible hors périmètre refusée par le Core", r.status_code in (400, 403, 409, 422), r.status_code)
print("RÉSULTAT :", "OK" if not FAILS else f"ÉCHEC {FAILS}"); sys.exit(1 if FAILS else 0)
