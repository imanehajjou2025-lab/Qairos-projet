"""Exercice réel sur la pile Docker : rotation de clé, sauvegarde chiffrée, perte du fichier de clé,
restauration, reprise du scellement et vérification de la chaîne complète.

Usage : python scripts/e2e_key_restore.py --core http://localhost:8100 --container qairos-e2e-core-1
Crée une organisation éphémère (mots de passe aléatoires, jamais affichés)."""
import argparse, json, secrets, subprocess, sys, time
import httpx

FAILS = []
def check(name, cond, detail=""):
    print(("OK    " if cond else "ECHEC ") + name + (f"  {detail}" if not cond else ""))
    if not cond: FAILS.append(name)

def dx(container, *cmd, env=None):
    e = [x for k, v in (env or {}).items() for x in ("-e", f"{k}={v}")]
    return subprocess.run(["docker", "exec", *e, container, *cmd], capture_output=True, text=True)

ap = argparse.ArgumentParser(); ap.add_argument("--core", default="http://localhost:8100"); ap.add_argument("--container", default="qairos-e2e-core-1")
a = ap.parse_args()
slug = f"drill{int(time.time())}"; pw = secrets.token_urlsafe(18) + "Aa1!"; email = f"admin@{slug}.ma"
r = dx(a.container, "python", "-m", "app.cli", "create-org", "--name", slug, "--slug", slug, "--admin-email", email, "--admin-name", "Admin Drill", env={"QAIROS_ADMIN_PASSWORD": pw})
check("organisation créée", r.returncode == 0, r.stderr[:200]); org_id = r.stdout.split("(")[1].split(")")[0]
c = httpx.Client(base_url=a.core, timeout=60)
tok = lambda e: {"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"email": e, "password": pw}).json()["access_token"]}
adm = tok(email)
r = c.post("/api/v1/users", headers=adm, json={"email": f"rssi@{slug}.ma", "full_name": "Rssi Drill", "password": pw, "role": "rssi"}); check("rssi créé", r.status_code == 201, r.text[:150])
h = tok(f"rssi@{slug}.ma")
def evidence_and_seal(n):
    r = c.post("/api/v1/evidence", headers=h, files={"file": (f"p{n}.txt", f"preuve {n} {secrets.token_hex(8)}".encode())}, data={"title": f"preuve {n}"}); assert r.status_code == 201, r.text
    return c.post("/api/v1/ledger/seal", headers=h)
r = evidence_and_seal(1); check("bloc 1 scellé", r.status_code == 201, r.text[:150])
keys = c.get("/api/v1/ledger/keys", headers=h).json(); k1 = keys[0]["key_id"]
r = c.post("/api/v1/ledger/keys/rotate", headers=h); check("rotation de clé", r.status_code == 201, r.text[:150])
r = evidence_and_seal(2); check("bloc 2 scellé avec la nouvelle clé", r.status_code == 201, r.text[:150])
keys = c.get("/api/v1/ledger/keys", headers=h).json(); k2 = [k["key_id"] for k in keys if k["key_id"] != k1][0]
v = c.get("/api/v1/ledger/verify", headers=h).json(); check("chaîne valide après rotation (2 clés)", v["ok"], v)
pp = secrets.token_urlsafe(20)
for kid, nm in ((k1, "k1"), (k2, "k2")):
    r = dx(a.container, "python", "-m", "app.cli", "ledger-key-backup", "--org-id", org_id, "--key-id", kid, "--out", f"/tmp/{slug}-{nm}.json", env={"QAIROS_KEY_PASSPHRASE": pp})
    check(f"sauvegarde chiffrée {nm}", r.returncode == 0, r.stderr[:200])
bk = dx(a.container, "cat", f"/tmp/{slug}-k2.json").stdout
check("la sauvegarde est chiffrée (aucun octet de la graine en clair)", "QKEY" not in bk and bool(json.loads(bk)))
files = [f"/data/ledger/{org_id}.{k[:16]}.key" for k in (k1, k2) if dx(a.container, "test", "-f", f"/data/ledger/{org_id}.{k[:16]}.key").returncode == 0]
check("fichiers de clés présents (2)", len(files) == 2, files)
for f in files: dx(a.container, "rm", "-f", f)   # PERTE DES CLÉS (volume détruit)
r = evidence_and_seal(3); check("scellement refusé sans clé : 409 explicite, aucune régénération silencieuse", r.status_code == 409 and "restaurez-la" in r.text, f"{r.status_code} {r.text[:150]}")
v = c.get("/api/v1/ledger/verify", headers=h).json(); check("la vérification fonctionne sans clé privée (clés publiques en base)", v["ok"], v)
bad = dx(a.container, "python", "-m", "app.cli", "ledger-key-restore", "--file", f"/tmp/{slug}-k2.json", env={"QAIROS_KEY_PASSPHRASE": "mauvaise-passphrase"})
check("restauration refusée avec une mauvaise passphrase", bad.returncode != 0)
for nm in ("k1", "k2"):
    r = dx(a.container, "python", "-m", "app.cli", "ledger-key-restore", "--file", f"/tmp/{slug}-{nm}.json", env={"QAIROS_KEY_PASSPHRASE": pp})
    check(f"clé {nm} restaurée", r.returncode == 0, r.stderr[:200])
evidence_and_seal(4) if False else c.post("/api/v1/evidence", headers=h, files={"file": ("p4.txt", b"preuve apres restauration " + secrets.token_hex(4).encode())}, data={"title": "p4"}); r = c.post("/api/v1/ledger/seal", headers=h); check("scellement repris après restauration", r.status_code == 201, f"{r.status_code} {r.text[:150]}")
v = c.get("/api/v1/ledger/verify", headers=h).json(); check("chaîne complète valide après restauration", v["ok"], v)
blocks = c.get("/api/v1/ledger/blocks", headers=h).json(); check("3 blocs, signés par 2 clés différentes", len(blocks) == 3 and len({b["key_id"] for b in blocks}) == 2, [b["key_id"][:8] for b in blocks])
for f in (f"/tmp/{slug}-k1.json", f"/tmp/{slug}-k2.json"): dx(a.container, "rm", "-f", f)
print("RÉSULTAT :", "tout OK" if not FAILS else f"{len(FAILS)} échec(s): {FAILS}"); sys.exit(1 if FAILS else 0)
