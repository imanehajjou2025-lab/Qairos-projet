# ruff: noqa: E501
"""Mise à niveau et vérification d'un jeton OpenTimestamps (5A) contre l'en-tête de bloc Bitcoin.

    python scripts/ots_check.py validation/ots/5a-validation.ots validation/ots/5a-validation.json

1. interroge les calendriers : « en attente » → attestation d'un bloc Bitcoin (quelques heures après l'envoi) ;
2. récupère l'en-tête (80 octets) de ce bloc sur un explorateur public (seul le numéro de bloc est envoyé) ;
3. recalcule la racine de Merkle depuis l'empreinte et la compare à l'en-tête : OK / KO avec la raison.
Le jeton mis à niveau est réécrit sur place. Aucun secret, aucune donnée de l'organisation : une empreinte seulement.
"""

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "core")]
EXPLORER = "https://blockstream.info/api"


def _get(path: str) -> str:
    with urllib.request.urlopen(f"{EXPLORER}{path}", timeout=30) as r:  # noqa: S310 - URL fixe https
        return r.read().decode().strip()


def main() -> int:
    from bitcoin.core import CBlockHeader
    from opentimestamps.core.notary import BitcoinBlockHeaderAttestation

    from app.services import anchoring as a

    token_path, meta_path = Path(sys.argv[1]), Path(sys.argv[2])
    digest = json.loads(meta_path.read_text(encoding="utf-8"))["sha256"]
    token, heights = a.ots_upgrade(token_path.read_bytes())
    token_path.write_bytes(token)
    if not heights:
        print("EN ATTENTE : aucun bloc Bitcoin n'atteste encore cette empreinte (réessayer plus tard).")
        return 2
    detached = a.ots_load(token)
    if detached.timestamp.msg != bytes.fromhex(digest):
        print("KO : le jeton ne correspond pas à l'empreinte annoncée.")
        return 1
    for msg, att in detached.timestamp.all_attestations():
        if not isinstance(att, BitcoinBlockHeaderAttestation):
            continue
        block_hash = _get(f"/block-height/{att.height}")
        header = CBlockHeader.deserialize(bytes.fromhex(_get(f"/block/{block_hash}/header")))
        when = att.verify_against_blockheader(msg, header)  # lève VerificationError si la racine ne correspond pas
        print(f"OK : l'empreinte est attestée par le bloc Bitcoin {att.height} ({block_hash[:16]}…), "
              f"horodatage {when} (secondes Unix).")
        return 0
    print("KO : aucune attestation Bitcoin exploitable.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
