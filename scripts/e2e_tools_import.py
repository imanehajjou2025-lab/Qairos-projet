"""Exercice RÉEL : outils Docker épinglés (Gitleaks, Trivy) → paquet → Core (pile Docker) → observations rattachées.
Cible : dossier jetable contenant de faux secrets et de l'IaC volontairement faible (fournis par --path).
Usage : python scripts/e2e_tools_import.py --path DOSSIER [--core http://localhost:8100] [--container qairos-e2e-core-1]"""
import argparse, os, secrets, subprocess, sys, time
import httpx

ap = argparse.ArgumentParser(); ap.add_argument("--path", required=True); ap.add_argument("--core", default="http://localhost:8100")
ap.add_argument("--container", default="qairos-e2e-core-1"); ap.add_argument("--zap-url"); ap.add_argument("--network", default="qairos-e2e_default"); ap.add_argument("--tools", nargs="*", default=["gitleaks", "trivy-config", "trivy-fs"])
a = ap.parse_args()
FAILS = []
SECRETS = [open(os.path.join(a.path, "tok.txt")).read().strip()] if os.path.exists(os.path.join(a.path, "tok.txt")) else []
def check(n, c, d=""):
    print(("OK    " if c else "ECHEC ") + n + (f"  {d}" if not c else "")); (FAILS.append(n) if not c else None)

slug = f"tools{int(time.time())}"; pw = secrets.token_urlsafe(18) + "Aa1!"; email = f"admin@{slug}.ma"
r = subprocess.run(["docker", "exec", "-e", f"QAIROS_ADMIN_PASSWORD={pw}", a.container, "python", "-m", "app.cli", "create-org", "--name", slug,
                    "--slug", slug, "--admin-email", email, "--admin-name", "Admin"], capture_output=True, text=True, check=False)
check("organisation créée", r.returncode == 0, r.stderr[:200])
c = httpx.Client(base_url=a.core, timeout=60)
h = {"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["access_token"]}
scope = c.post("/api/v1/scopes", headers=h, json={"name": "Depot-demo", "targets": ["app-demo", "lab-legacy"]}).json()
asset = c.post("/api/v1/assets", headers=h, json={"name": "app-demo", "type": "app", "hostname": "app-demo", "criticality": 3}).json()
env = {**os.environ, "QAIROS_EMAIL": email, "QAIROS_PASSWORD": pw}
for tool in a.tools:
    p = subprocess.run([sys.executable, "scripts/qairos_tools.py", tool, "--path", a.path, "--target", "app-demo", "--scope-id", scope["id"],
                        "--core", a.core, *(["--url", a.zap_url, "--network", a.network] if tool == "zap-baseline" else []), *(["--vuln"] if tool == "trivy-fs" and os.environ.get("QAIROS_TRIVY_OFFLINE") == "1" else [])], env=env, capture_output=True, text=True, check=False, timeout=1800)
    print("   ", (p.stdout or p.stderr).strip().replace("\n", " | ")[:300])
    check(f"{tool} : exécution + import", p.returncode == 0, (p.stderr or p.stdout)[-300:])
obs = c.get("/api/v1/observations", headers=h, params={"limit": 200}).json()
obs = obs.get("items", obs) if isinstance(obs, dict) else obs
by = {}
for o in obs: by.setdefault((o["source_tool"], o["type"]), []).append(o)
print("   observations :", {f"{k[0]}/{k[1]}": len(v) for k, v in by.items()})
check("secrets Gitleaks importés", len(by.get(("gitleaks", "secret"), [])) >= 1)
check("configurations Trivy importées", any(k[0] == "trivy" for k in by))
blob = str(obs)
check("valeur du secret absente des observations", not any(v and v in blob for v in SECRETS))
check("rattachées à l'actif app-demo (match confirmé)", len(obs) > 0 and all(any(m.get("asset_id") == asset["id"] for m in o["matches"]) for o in obs), obs[0]["matches"] if obs else "")
print("RÉSULTAT :", "OK" if not FAILS else f"ÉCHEC {FAILS}")
sys.exit(1 if FAILS else 0)
