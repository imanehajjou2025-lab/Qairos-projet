# ruff: noqa: E501, S101
"""qairos-verify — vérificateur autonome du registre QAIROS, sans base de données ni accès au Core.

Entrées : un export (`GET /api/v1/ledger/export`) et, au choix, un dépôt Git d'ancrage (URL ou chemin
de clone) et/ou des jetons RFC 3161 (avec le certificat de la TSA, vérifiés par `openssl ts -verify`).
Contrôles : chaînage et empreintes des blocs, racines de Merkle, signatures ML-DSA-65, puis
comparaison avec les ancrages externes (réécriture, troncature, remplacement de clé, battement).

Usage : python scripts/qairos_verify.py export.json [--git REMOTE] [--tsa-ca ca.pem --tsa-cert tsa.pem]
Code de sortie : 0 = conforme, 1 = anomalie détectée, 2 = erreur d'usage.
Nécessite le paquet `qairos-core` (moteurs purs : Merkle, ML-DSA, comparaison d'ancrages).
"""

import argparse
import base64
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
import os  # noqa: E402

os.environ.setdefault("JWT_SECRET", "x" * 40)  # la configuration du Core n'est pas utilisée ici
os.environ.setdefault("ENVIRONMENT", "dev")
from app.engines.ledger import anchors as pure  # noqa: E402
from app.engines.ledger import block_hash, merkle_root  # noqa: E402
from app.services import ledger_signer as signer  # noqa: E402

GENESIS = "0" * 64


def check_export(doc: dict) -> list[str]:
    problems: list[str] = []
    keys = {k["key_id"]: bytes.fromhex(k["public_key"]) for k in doc["keys"]}
    prev = GENESIS
    for i, b in enumerate(doc["blocks"]):
        if b["index"] != i:
            problems.append(f"bloc {i} : index discontinu")
        if b["prev_hash"] != prev:
            problems.append(f"bloc {b['index']} : chaînage rompu")
        if b["entries"] and merkle_root(b["entries"]) != b["merkle_root"]:
            problems.append(f"bloc {b['index']} : racine de Merkle incorrecte")
        expected = block_hash(b["index"], b["prev_hash"], b["merkle_root"], b["created_at"], doc["org_id"])
        if expected != b["block_hash"]:
            problems.append(f"bloc {b['index']} : empreinte incorrecte")
        pub = keys.get(b["key_id"])
        if pub is None or not signer.verify(pub, bytes.fromhex(b["block_hash"]), bytes.fromhex(b["signature"])):
            problems.append(f"bloc {b['index']} : signature ML-DSA invalide")
        prev = b["block_hash"]
    return problems


def git_records(remote: str, org_id: str) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "clone", "-q", remote, tmp], check=True, capture_output=True)  # noqa: S603, S607
        out = []
        for f in sorted((Path(tmp) / org_id).rglob("*.json")):
            try:
                out.append(json.loads(f.read_text(encoding="utf-8")))
            except ValueError:
                continue
        return out


def check_tsa(doc: dict, ca: str | None, cert: str | None) -> list[str]:
    problems = []
    for t in doc.get("tsa_tokens", []):
        token = base64.b64decode(t["token_b64"])
        digest = bytes.fromhex(t["record_sha256"])
        if pure.record_sha256(t["record"]) != t["record_sha256"] or b"\x04\x20" + digest not in token:
            problems.append(f"jeton TSA incohérent pour {t['record'].get('kind')}")
            continue
        if ca:
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "r.tsr").write_bytes(token)
                (Path(tmp) / "d.bin").write_bytes(digest)
                r = subprocess.run(  # noqa: S603
                    ["openssl", "ts", "-verify", "-digest", digest.hex(), "-in", str(Path(tmp) / "r.tsr"),  # noqa: S607
                     "-CAfile", ca] + (["-untrusted", cert] if cert else []),
                    capture_output=True, text=True,
                )  # fmt: skip
                if r.returncode != 0:
                    problems.append(f"signature TSA invalide ({r.stderr.strip()[:100]})")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("export")
    ap.add_argument("--git")
    ap.add_argument("--tsa-ca")
    ap.add_argument("--tsa-cert")
    ap.add_argument("--heartbeat-max-hours", type=int, default=48)
    a = ap.parse_args()
    doc = json.loads(Path(a.export).read_text(encoding="utf-8"))
    problems = check_export(doc)
    print(f"export : {len(doc['blocks'])} bloc(s), {len(doc['keys'])} clé(s) — "
          f"{'conforme' if not problems else str(len(problems)) + ' anomalie(s)'}")  # fmt: skip
    problems += check_tsa(doc, a.tsa_ca, a.tsa_cert)
    if a.git:
        blocks = [{"index": b["index"], "block_hash": b["block_hash"], "merkle_root": b["merkle_root"],
                   "key_id": b["key_id"]} for b in doc["blocks"]]  # fmt: skip
        keys = [{"key_id": k["key_id"], "public_key_sha256": hashlib.sha256(bytes.fromhex(k["public_key"])).hexdigest()}
                for k in doc["keys"]]  # fmt: skip
        res = pure.compare(git_records(a.git, doc["org_id"]), blocks, keys, now=datetime.now(UTC),
                           heartbeat_max_age=timedelta(hours=a.heartbeat_max_hours))  # fmt: skip
        print(f"ancrage Git : {res['records']} enregistrement(s), tête ancrée {res['anchored_head']}")
        problems += [f"{x['type']} : {x['reason']}" for x in res["alerts"]]
        for w in res["warnings"]:
            print("avertissement :", w)
    for p in problems:
        print("ANOMALIE :", p)
    print("RÉSULTAT :", "CONFORME" if not problems else "NON CONFORME")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
