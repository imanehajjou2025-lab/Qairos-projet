# ruff: noqa: E501
"""qairos-verify-certificate — contrôle d'un certificat de conformité QAIROS par un TIERS, sans accès au Core ni à sa base.

Usage : python scripts/qairos_verify_certificate.py certificat.json --public-key CLE_HEX_OU_FICHIER [--tsa-ca ca.pem] [--ots-verify]
Contrôles : signature ML-DSA-65 du certificat, empreinte et signature des blocs, inclusion Merkle de chaque preuve,
enregistrements d'ancrage, jetons RFC 3161 (si --tsa-ca), jetons OpenTimestamps (cohérence avec l'enregistrement ;
confirmation Bitcoin attestée dans le jeton ; --ots-verify appelle en plus le client officiel `ots verify`, qui
interroge un nœud ou un explorateur Bitcoin).
IMPORTANT : fournissez --public-key obtenue HORS BANDE (site de l'organisation, remise en main propre). Sans elle, la clé
embarquée prouve la cohérence du document mais pas son origine : le rapport le dit.
Code de sortie : 0 = conforme, 1 = anomalie, 2 = usage."""

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
os.environ.setdefault("JWT_SECRET", "x" * 40)
os.environ.setdefault("ENVIRONMENT", "dev")
from app.engines.ledger import certificate as engine  # noqa: E402
from app.services import anchoring  # noqa: E402
from app.services import ledger_signer as signer  # noqa: E402


def load_key(arg: str | None) -> bytes | None:
    if not arg:
        return None
    p = Path(arg)
    text = p.read_text().strip() if p.exists() else arg.strip()
    return bytes.fromhex(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("certificate")
    ap.add_argument("--public-key")
    ap.add_argument("--tsa-ca")
    ap.add_argument("--ots-verify", action="store_true")
    a = ap.parse_args()
    try:
        cert = json.loads(Path(a.certificate).read_text(encoding="utf-8"))
        pub = load_key(a.public_key)
    except (OSError, ValueError) as exc:
        print(f"usage : {exc}", file=sys.stderr)
        return 2
    res = engine.verify(cert, signer.verify, pub)
    problems, warnings = list(res["problems"]), list(res["warnings"])
    for an in cert.get("anchors", []):
        tok = base64.b64decode(an["token_b64"]) if an.get("token_b64") else None
        if an["sink"] == "tsa" and tok and a.tsa_ca:
            try:
                anchoring.tsa_verify(tok, bytes.fromhex(an["record_sha256"]), ca_file=a.tsa_ca)
            except anchoring.SinkError as exc:
                problems.append(f"jeton RFC 3161 invalide : {exc}")
        elif an["sink"] == "tsa" and tok:
            warnings.append("jeton RFC 3161 non validé (fournissez --tsa-ca)")
        if an["sink"] == "ots" and tok:
            try:
                st = anchoring.ots_status(tok, an["record_sha256"])
                if not st["confirmed"]:
                    warnings.append("ancrage Bitcoin en attente de confirmation (quelques heures) : date non encore prouvée")
                elif a.ots_verify:
                    if shutil.which("ots") is None:
                        warnings.append("client `ots` absent : confirmation Bitcoin non revérifiée indépendamment (pip install opentimestamps-client)")
                    else:
                        with tempfile.TemporaryDirectory() as d:
                            f = Path(d) / "r.json"
                            f.write_bytes(bytes.fromhex(an["record_sha256"]))
                            (Path(d) / "r.json.ots").write_bytes(tok)
                            r = subprocess.run(["ots", "verify", "-d", an["record_sha256"], str(Path(d) / "r.json.ots")], capture_output=True, text=True, check=False)  # noqa: S603,S607
                            if r.returncode != 0:
                                problems.append("`ots verify` a échoué : " + (r.stderr or r.stdout).strip()[-200:])
            except anchoring.SinkError as exc:
                problems.append(f"jeton OpenTimestamps : {exc}")
    print(f"Certificat {cert.get('certificate_id', '?')} — {cert.get('title', '')}")
    print(f"Organisation : {cert.get('organization', {}).get('name', '?')} | émis le {cert.get('issued_at', '?')}")
    print(f"Preuves : {len(cert.get('evidence', []))} | ancrages : {res['anchors'] or 'aucun'}")
    for w in warnings:
        print("  AVERTISSEMENT :", w)
    for p in problems:
        print("  ANOMALIE :", p)
    print("RÉSULTAT :", "CONFORME" if not problems else "NON CONFORME")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
