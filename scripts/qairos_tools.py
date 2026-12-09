"""Exécute un outil de sécurité (Docker, version ÉPINGLÉE) → paquet ZIP + manifeste → import dans Core.

  python scripts/qairos_tools.py gitleaks      --path DOSSIER --target HOTE --scope-id ID
  python scripts/qairos_tools.py trivy-fs      --path DOSSIER ...   (secrets + configs ; --vuln ajoute les CVE)
  python scripts/qairos_tools.py trivy-config  --path DOSSIER ...   (IaC)
  python scripts/qairos_tools.py checkov       --path DOSSIER ...
  python scripts/qairos_tools.py zap-baseline  --url http://hote --target HOTE [--network RESEAU_DOCKER] ...
  python scripts/qairos_tools.py sonarcloud    --project-key CLE --organization ORG --target HOTE ...

Identifiants Core : QAIROS_EMAIL / QAIROS_PASSWORD (variables d'environnement). SonarCloud : SONAR_TOKEN
(variable d'environnement uniquement ; jamais en argument, jamais journalisé). `--dry-run` écrit le paquet sans l'envoyer.
Les cibles sont celles d'un périmètre (Scope) déclaré : Core refuse tout hôte hors périmètre. Aucun exploit.
L'import manuel d'un rapport (POST /imports/packages) reste possible en parallèle."""
import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

IMAGES = {  # épinglées par empreinte locale vérifiée (jamais « latest » dans une configuration reproductible)
    "trivy": "aquasec/trivy@sha256:be1190afcb28352bfddc4ddeb71470835d16462af68d310f9f4bca710961a41e",  # 0.70.0
    "gitleaks": "zricethezav/gitleaks@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f",  # 8.30.1
    "checkov": os.environ.get("QAIROS_CHECKOV_IMAGE", "bridgecrew/checkov:3.2.510"),
    "zap": os.environ.get("QAIROS_ZAP_IMAGE", "ghcr.io/zaproxy/zaproxy:2.16.1"),
}
VERSIONS = {"trivy": "0.70.0", "gitleaks": "8.30.1"}
TIMEOUT = int(os.environ.get("QAIROS_TOOL_TIMEOUT", "1800"))


def docker(args: list[str], timeout: int = TIMEOUT) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, check=False)


def run_tool(a, work: Path) -> tuple[str, str, str, str]:
    """Retourne (importeur, nom du rapport, version, commande)."""
    mount = ["-v", f"{Path(a.path).resolve()}:/src:ro"] if getattr(a, "path", None) else []
    out = ["-v", f"{work}:/out"]
    if a.cmd == "gitleaks":
        r = docker(["run", "--rm", *mount, *out, IMAGES["gitleaks"], "detect", "--no-git", "--source", "/src", "-f", "json",
                    "-r", "/out/report.json", "--redact", "--exit-code", "0"])
        return "gitleaks", "report.json", VERSIONS["gitleaks"], "gitleaks detect --no-git --redact -f json" if r.returncode == 0 else fail(r)
    if a.cmd in ("trivy-fs", "trivy-config"):
        mode = "fs" if a.cmd == "trivy-fs" else "config"
        extra = ["--scanners", "vuln,secret,misconfig" if a.vuln else "secret,misconfig"] if mode == "fs" else []
        cache = ["-v", f"{os.environ.get('QAIROS_TRIVY_CACHE', 'qairos-trivy-cache')}:/root/.cache"]
        if os.environ.get("QAIROS_TRIVY_OFFLINE") == "1":  # base déjà en cache (aucun téléchargement) : peut être ancienne, voir metadata.json
            extra += ["--skip-db-update", "--skip-java-db-update"]
        r = docker(["run", "--rm", *mount, *out, *cache, IMAGES["trivy"], mode, "--format", "json", "-o", "/out/report.json", *extra, "/src"])
        return "trivy", "report.json", VERSIONS["trivy"], f"trivy {mode} --format json" if r.returncode == 0 else fail(r)
    if a.cmd == "checkov":
        r = docker(["run", "--rm", *mount, *out, IMAGES["checkov"], "-d", "/src", "-o", "json", "--output-file-path", "/out", "--soft-fail"])
        ver = IMAGES["checkov"].rsplit(":", 1)[-1]
        return "checkov", "results_json.json", ver, "checkov -d . -o json --soft-fail" if r.returncode == 0 else fail(r)
    if a.cmd == "zap-baseline":
        net = ["--network", a.network] if a.network else []
        r = docker(["run", "--rm", "-u", "0", *net, "-v", f"{work}:/zap/wrk:rw", IMAGES["zap"], "zap-baseline.py", "-t", a.url,
                    "-J", "report.json", "-I"])  # -I : ne pas échouer sur les alertes ; passif uniquement (baseline), aucune attaque active
        if not (work / "report.json").exists():
            fail(r)
        return "zap", "report.json", IMAGES["zap"].rsplit(":", 1)[-1], "zap-baseline.py (passif)"
    raise SystemExit("outil inconnu")


def fail(r: subprocess.CompletedProcess) -> str:
    sys.exit(f"échec de l'outil (code {r.returncode}) : {(r.stderr or r.stdout).strip()[-400:]}")


def sonarcloud(a, work: Path) -> tuple[str, str, str, str]:
    import httpx
    token = os.environ.get("SONAR_TOKEN")
    if not token:
        sys.exit("SONAR_TOKEN absent de l'environnement (jamais en argument ni dans le dépôt)")
    issues, page = [], 1
    with httpx.Client(base_url="https://sonarcloud.io", auth=(token, ""), timeout=60) as c:
        while page <= 20:
            r = c.get("/api/issues/search", params={"componentKeys": a.project_key, "organization": a.organization,
                                                      "ps": 500, "p": page, "resolved": "false"})
            if r.status_code != 200:
                sys.exit(f"SonarCloud : HTTP {r.status_code}")
            d = r.json()
            issues += d["issues"]
            if page * 500 >= d["paging"]["total"]:
                break
            page += 1
    (work / "report.json").write_text(json.dumps({"projectKey": a.project_key, "issues": issues}, ensure_ascii=False), encoding="utf-8")
    return "sonarcloud", "report.json", "api-v1", "GET /api/issues/search (resolved=false)"


def package(importer: str, name: str, version: str, command: str, a, work: Path) -> bytes:
    data = (work / name).read_bytes()
    path = f"{importer}/report.json"
    manifest = {"schema_version": "0.1", "campaign": {"kind": "periodic", "label": f"{a.cmd}"},
                "collected_at": datetime.now(UTC).isoformat(), "collected_by": "qairos_tools.py",
                "files": [{"path": path, "tool": importer, "tool_version": version, "target": a.target,
                           "command": command[:1000], "sha256": hashlib.sha256(data).hexdigest()}]}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest))
        z.writestr(path, data)
    return buf.getvalue()


def send(a, blob: bytes) -> int:
    import httpx
    email, pw = os.environ.get("QAIROS_EMAIL"), os.environ.get("QAIROS_PASSWORD")
    if not (email and pw):
        sys.exit("QAIROS_EMAIL / QAIROS_PASSWORD requis dans l'environnement")
    with httpx.Client(base_url=a.core, timeout=120) as c:
        tok = c.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        r = c.post("/api/v1/imports/packages", headers=h, data={"scope_id": a.scope_id},
                   files={"file": (f"{a.cmd}.zip", blob, "application/zip")})
        if r.status_code != 202:
            sys.exit(f"import refusé : HTTP {r.status_code} {r.text[:200]}")
        tid = r.json()["id"] if "id" in r.json() else r.json()["task_id"]
        for _ in range(300):
            t = c.get(f"/api/v1/tasks/{tid}", headers=h).json()
            if t["status"] in ("success", "failure", "failed"):
                print("import :", t["status"], json.dumps(t.get("result") or {}, ensure_ascii=False)[:400])
                return 0 if t["status"] == "success" else 1
            time.sleep(1)
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["gitleaks", "trivy-fs", "trivy-config", "checkov", "zap-baseline", "sonarcloud"])
    ap.add_argument("--path"); ap.add_argument("--url"); ap.add_argument("--network")
    ap.add_argument("--project-key"); ap.add_argument("--organization")
    ap.add_argument("--target", required=True, help="hôte du périmètre auquel rattacher les observations")
    ap.add_argument("--scope-id"); ap.add_argument("--core", default=os.environ.get("QAIROS_CORE_URL", "http://127.0.0.1:8100"))
    ap.add_argument("--vuln", action="store_true", help="trivy-fs : active la base de vulnérabilités (téléchargement ~150 Mo)")
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--out", help="écrit le ZIP ici")
    a = ap.parse_args()
    if a.cmd in ("gitleaks", "trivy-fs", "trivy-config", "checkov") and not a.path:
        sys.exit("--path requis")
    if a.cmd == "zap-baseline" and not a.url:
        sys.exit("--url requis")
    if not a.dry_run and not a.scope_id:
        sys.exit("--scope-id requis (ou --dry-run)")
    with tempfile.TemporaryDirectory(prefix="qairos-tool-") as w:
        work = Path(w)
        work.chmod(0o777)
        imp, name, ver, cmd = sonarcloud(a, work) if a.cmd == "sonarcloud" else run_tool(a, work)
        blob = package(imp, name, ver, cmd, a, work)
    print(f"rapport {imp} {ver} : {len(blob)} octets (ZIP), sha256={hashlib.sha256(blob).hexdigest()[:16]}")
    if a.out:
        Path(a.out).write_bytes(blob)
    return 0 if a.dry_run else send(a, blob)


if __name__ == "__main__":
    sys.exit(main())
