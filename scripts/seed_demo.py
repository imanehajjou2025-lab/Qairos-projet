# ruff: noqa: E501
"""Peuple une organisation de démonstration (mini entreprise de test) via l'API du Core, pour visualiser le frontend.

Les données sont réelles dans le Core (actifs, services, risques, audit, preuves scellées, certificat) mais fictives
dans leur contenu métier : l'organisation s'appelle « Mini Entreprise Test ». Idempotent : relancer ne duplique rien.
Usage : python scripts/seed_demo.py http://127.0.0.1:8100 admin@mini-entreprise-test.ma MOT_DE_PASSE [--scan]"""
import sys
import time

import httpx

core, email, pw = sys.argv[1:4]
scan = "--scan" in sys.argv
c = httpx.Client(base_url=core + "/api/v1", timeout=120)
tok = c.post("/auth/login", json={"email": email, "password": pw}).json()["access_token"]
h = {"Authorization": f"Bearer {tok}"}


def as_role(role):
    t = c.post("/auth/login", json={"email": f"{role}@{email.split('@')[1]}", "password": pw}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def get(p, hd=None, **kw):
    return c.get(p, headers=hd or h, **kw).json()


def post(p, body=None, hd=None, **kw):
    r = c.post(p, headers=hd or h, json=body, **kw)
    if r.status_code >= 400:
        print("  !", p, r.status_code, r.text[:140])
    return r


def wait(tid):
    for _ in range(240):
        t = get(f"/tasks/{tid}")
        if t["status"] in ("success", "failure", "failed"):
            return t["status"]
        time.sleep(1)


# --- utilisateurs par rôle -------------------------------------------------------------------
domain = email.split("@")[1]
have = {u["email"] for u in get("/users")}
for role, name in [("rssi", "Imane RSSI"), ("analyst", "Youssef Analyste"), ("auditor", "Nadia Auditrice"), ("executive", "Karim Direction")]:
    if f"{role}@{domain}" not in have:
        post("/users", {"email": f"{role}@{domain}", "full_name": name, "role": role, "password": pw})

# --- actifs ----------------------------------------------------------------------------------
existing = {a["name"]: a for a in get("/assets?limit=500")}
spec = [
    ("Boutique web (frontal)", "app", "shop.mini-entreprise-test.ma", 4, 3, True),
    ("API commandes", "app", "api.mini-entreprise-test.ma", 4, 4, False),
    ("Base clients", "it", "db-clients.int", 4, 4, False),
    ("Passerelle de paiement", "network", "pay-gw.int", 4, 4, True),
    ("VPN d'administration", "network", "vpn.mini-entreprise-test.ma", 3, 3, True),
    ("Serveur de sauvegarde", "it", "backup.int", 3, 3, False),
    ("CDN images", "cloud", "cdn.mini-entreprise-test.ma", 2, 1, True),
    ("lab-legacy", "it", "lab-legacy", 3, 3, True),
]
for name, typ, host, crit, lvl, net in spec:
    if name not in existing:
        post("/assets", {"name": name, "type": typ, "hostname": host, "fqdn": host if "." in host else None, "owner": "Équipe SI", "criticality": crit, "dgssi_level": lvl, "internet_exposed": net})
assets = {a["name"]: a["id"] for a in get("/assets?limit=500")}

# --- services métier (durée de confidentialité X) --------------------------------------------
svc_spec = [
    ("Dossiers clients et paiement", 4, 25, ["Boutique web (frontal)", "API commandes", "Base clients", "Passerelle de paiement"]),
    ("Facturation", 3, 10, ["API commandes", "Serveur de sauvegarde"]),
    ("Catalogue produits", 2, 2, ["Boutique web (frontal)", "CDN images"]),
]
have_s = {s["name"]: s["id"] for s in get("/services")}
for name, lvl, years, members in svc_spec:
    if name not in have_s:
        have_s[name] = post("/services", {"name": name, "dgssi_level": lvl, "confidentiality_years": years, "justification": "Démonstration (loi 09-08 : données personnelles)"}).json().get("id")
        for m in members:
            post(f"/services/{have_s[name]}/assets", {"asset_id": assets[m]})
if not get("/dependencies"):
    for s, t in [("Boutique web (frontal)", "API commandes"), ("API commandes", "Base clients"), ("API commandes", "Passerelle de paiement"), ("VPN d'administration", "Base clients")]:
        post("/dependencies", {"source_asset_id": assets[s], "target_asset_id": assets[t], "kind": "depends_on"})

# --- risques ---------------------------------------------------------------------------------
rssi, auditor = as_role("rssi"), as_role("auditor")
if not get("/risks", rssi):
    sc = post("/risk-scenarios", hd=rssi, body={"name": "Collecte maintenant, déchiffrement plus tard", "description": "Harvest now, decrypt later", "threat": "Adversaire capturant les flux chiffrés RSA/ECC"}).json().get("id")
    for title, l, i in [("Capture des échanges clients puis déchiffrement quantique", 3, 5), ("Fuite de la base clients par injection SQL", 3, 4), ("Indisponibilité de la passerelle de paiement", 2, 4), ("Perte de sauvegardes", 2, 3)]:
        post("/risks", {"title": title, "likelihood": l, "impact": i, "scenario_id": sc if "quantique" in title else None}, hd=rssi)

# --- audit -----------------------------------------------------------------------------------
if not get("/audits", auditor):
    post("/audits", {"name": "Audit de préparation post-quantique 2026", "template": "pqc_readiness", "campaign": "periodic"}, hd=auditor)
    post("/audits", {"name": "Audit ISO 27001 annuel", "template": "standard", "campaign": "initial"}, hd=auditor)

# --- scan cryptographique réel du lab + évaluation quantique ---------------------------------
if scan:
    if not get("/scopes"):
        post("/scopes", {"name": "Lab mini entreprise de test", "targets": ["lab-legacy", "lab-pqc"]})
    scope = get("/scopes")[0]["id"]
    r = post("/crypto/scan", {"scope_id": scope, "targets": [{"host": "lab-legacy", "port": 443, "protocol": "tls"}]})
    if r.status_code < 300:
        print("scan crypto :", wait(r.json()["task_id"]))
    r = post("/quantum/assess")
    if r.status_code < 300:
        print("évaluation quantique :", wait(r.json().get("task_id") or r.json()["id"]))

# --- preuves : dépôt, scellement ML-DSA, certificat -------------------------------------------
if not get("/ledger/certificates", rssi):
    ids = []
    for n, text in [("Rapport de scan TLS du VPN", "Scan TLS du VPN : RSA-2048, TLS 1.2 (démonstration)"), ("Plan de migration PQC", "Plan : migrer le VPN en TLS hybride X25519MLKEM768 (démonstration)")]:
        r = c.post("/evidence", headers=rssi, data={"title": n, "kind": "document"}, files={"file": (n.replace(" ", "_") + ".txt", text.encode(), "text/plain")})
        if r.status_code < 300:
            ids.append(r.json()["id"])
        else:
            print("  ! evidence", r.status_code, r.text[:140])
    if ids:
        print("scellement :", post("/ledger/seal", hd=rssi).status_code)
        print("certificat :", post("/ledger/certificates", {"title": "Préparation PQC — preuves de scan et de plan", "statement": "Le scan TLS du VPN et le plan de migration PQC ont été produits et scellés à cette date.", "evidence_ids": ids}, hd=rssi).status_code)
print("OK — organisation de démonstration prête.")
