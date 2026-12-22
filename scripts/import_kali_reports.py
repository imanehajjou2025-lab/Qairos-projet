"""Importe dans le Core les rapports réels produits sur la VM Kali (Nmap, Lynis, OpenSCAP).

Usage : python scripts/import_kali_reports.py --dir validation/kali-reports --kali-ip 192.168.1.13
Identifiants : fichier frontend/.demo-credentials.local (ligne 1 = e-mail admin, ligne 2 = mot de passe) ou
variables QAIROS_EMAIL / QAIROS_PASSWORD. Aucun secret n'est affiché. Crée si besoin un périmètre et un actif
« kali-lab » pour que les observations soient rattachées, puis envoie un paquet ZIP avec manifeste.
"""

import argparse
import hashlib
import io
import json
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx

FILES = [("nmap", "nmap-kali.xml", "nmap -sV --top-ports 1000"),
         ("lynis", "lynis-report.dat", "lynis audit system --quick"),
         ("openscap", "openscap-results.xml", "oscap xccdf eval --profile anssi_bp28_intermediary ssg-debian13-ds.xml")]  # fmt: skip


def login(c: httpx.Client, email: str, pw: str) -> dict:
    r = c.post("/api/v1/auth/login", json={"email": email, "password": pw})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="validation/kali-reports")
    ap.add_argument("--kali-ip", required=True, help="cible rattachée aux rapports (adresse de la machine auditée)")
    ap.add_argument("--asset-name", default="kali-lab", help="nom de l'actif créé si absent")
    ap.add_argument("--report", action="append", metavar="OUTIL=FICHIER", help="rapport à importer (répétable) ; défaut : les trois rapports Kali")
    ap.add_argument("--core", default="http://127.0.0.1:8100")
    a = ap.parse_args()
    cred = Path("frontend/.demo-credentials.local").read_text(encoding="utf-8").splitlines()
    admin_email, pw = cred[0].strip(), cred[1].strip()
    analyst_email = admin_email.replace("admin@", "analyst@")
    with httpx.Client(base_url=a.core, timeout=120) as c:
        adm = login(c, admin_email, pw)
        scopes = c.get("/api/v1/scopes", headers=adm).json()
        scope = next((s for s in scopes if a.kali_ip in s["targets"]), None)
        if scope is None:
            r = c.post("/api/v1/scopes", headers=adm, json={"name": f"Périmètre {a.kali_ip}", "targets": [a.kali_ip], "exclusions": [], "rate_limit": 10})
            r.raise_for_status()
            scope = r.json()
        ana = login(c, analyst_email, pw)
        assets = c.get("/api/v1/assets", headers=ana).json()
        if not any(x.get("ip") == a.kali_ip for x in assets):
            r = c.post("/api/v1/assets", headers=ana, json={"name": a.asset_name, "type": "it", "ip": a.kali_ip, "hostname": a.asset_name, "criticality": 2, "dgssi_level": 2, "internet_exposed": False})
            r.raise_for_status()
        files, buf = [], io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            chosen = [(r.split("=", 1)[0], r.split("=", 1)[1], "import manuel") for r in a.report] if a.report else FILES
            for tool, name, cmd in chosen:
                data = (Path(a.dir) / name).read_bytes()
                path = f"{tool}/{name}"
                files.append({"path": path, "tool": tool, "target": a.kali_ip, "command": cmd, "sha256": hashlib.sha256(data).hexdigest()})
                z.writestr(path, data)
            manifest = {"schema_version": "0.1", "campaign": {"kind": "initial", "label": "validation-kali"}, "collected_at": datetime.now(UTC).isoformat(), "collected_by": "kali-manual", "files": files}
            z.writestr("manifest.json", json.dumps(manifest))
        r = c.post("/api/v1/imports/packages", headers=ana, data={"scope_id": scope["id"], "tool": "kali-manual"}, files={"file": ("kali.zip", buf.getvalue(), "application/zip")})
        print("envoi :", r.status_code)
        if r.status_code != 202:
            print(r.text[:300])
            return 1
        tid = r.json().get("id") or r.json().get("task_id")
        for _ in range(300):
            t = c.get(f"/api/v1/tasks/{tid}", headers=ana).json()
            if t["status"] in ("success", "failure", "failed"):
                print("tâche :", t["status"])
                print(json.dumps(t.get("result") or t.get("error"), ensure_ascii=False, indent=1)[:1800])
                return 0 if t["status"] == "success" else 1
            time.sleep(1)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
