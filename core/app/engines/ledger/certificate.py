# ruff: noqa: E501
"""Certificat de conformité vérifiable par un tiers (fonctions pures, sans base de données).

Format `qairos.certificate.v1` : JSON canonique signé en ML-DSA-65. Il embarque tout ce qu'il faut pour être
contrôlé hors de QAIROS : preuves (empreintes + chemins de Merkle), blocs signés qui les contiennent,
clés publiques, enregistrements d'ancrage et jetons (RFC 3161, OpenTimestamps).
Le vérificateur ne fait confiance qu'à la clé publique fournie hors bande (ou, à défaut, à celle embarquée,
et le dit : une clé embarquée prouve la cohérence, pas l'origine)."""

import base64
import hashlib
import json
from collections.abc import Callable
from typing import Any

from app.engines.ledger import block_hash, verify_inclusion
from app.engines.ledger.anchors import record_sha256

FORMAT = "qairos.certificate.v1"
VerifySig = Callable[[bytes, bytes, bytes], bool]  # (clé publique, message, signature) -> bool


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def signed_digest(cert: dict[str, Any]) -> bytes:
    """Empreinte du certificat SANS son champ `signature` : c'est ce que signe ML-DSA."""
    return hashlib.sha256(canonical({k: v for k, v in cert.items() if k != "signature"})).digest()


def verify(cert: dict[str, Any], verify_sig: VerifySig, trusted_public_key: bytes | None = None) -> dict[str, Any]:
    """Contrôles : format, signature du certificat, blocs (empreinte + signature), inclusion des preuves,
    enregistrements d'ancrage. Retourne {ok, problems, warnings, anchors}."""
    problems: list[str] = []
    warnings: list[str] = []
    if cert.get("format") != FORMAT:
        return {"ok": False, "problems": [f"format inconnu : {cert.get('format')!r}"], "warnings": [], "anchors": {}}
    keys = {k["key_id"]: bytes.fromhex(k["public_key"]) for k in cert.get("keys", [])}
    sig = cert.get("signature", {})
    signer_key = trusted_public_key or keys.get(sig.get("key_id", ""))
    if trusted_public_key is None:
        warnings.append("clé publique embarquée utilisée : fournissez la clé de l'organisation (hors bande) pour prouver l'origine")
    if signer_key is None:
        problems.append("clé de signature du certificat introuvable")
    elif not verify_sig(signer_key, signed_digest(cert), bytes.fromhex(sig.get("value", ""))):
        problems.append("signature du certificat invalide (document modifié ou mauvaise clé)")
    blocks = {b["index"]: b for b in cert.get("blocks", [])}
    org_id = cert.get("organization", {}).get("id", "")
    for idx, b in blocks.items():
        if block_hash(b["index"], b["prev_hash"], b["merkle_root"], b["created_at"], org_id) != b["block_hash"]:
            problems.append(f"bloc {idx} : empreinte incohérente")
        key = trusted_public_key if trusted_public_key and b["key_id"] == sig.get("key_id") else keys.get(b["key_id"])
        if key is None:
            warnings.append(f"bloc {idx} : clé {b['key_id'][:12]} non vérifiable (autre clé que celle du certificat)")
        elif not verify_sig(key, bytes.fromhex(b["block_hash"]), bytes.fromhex(b["signature"])):
            problems.append(f"bloc {idx} : signature ML-DSA invalide")
    for ev in cert.get("evidence", []):
        b = blocks.get(ev["block_index"])
        if b is None or not verify_inclusion(ev["sha256"], ev["proof"], b["merkle_root"]):
            problems.append(f"preuve {ev['sha256'][:12]} : absente du bloc {ev['block_index']}")
    anchors: dict[str, int] = {}
    for a in cert.get("anchors", []):
        if record_sha256(a["record"]) != a["record_sha256"]:
            problems.append(f"ancrage {a['sink']} : enregistrement modifié")
            continue
        head = a["record"].get("head_hash") or a["record"].get("block_hash")
        if a["record"].get("kind") == "block" and head not in {b["block_hash"] for b in blocks.values()}:
            problems.append(f"ancrage {a['sink']} : bloc inconnu du certificat")
            continue
        anchors[a["sink"]] = anchors.get(a["sink"], 0) + 1
    if not anchors:
        warnings.append("aucun ancrage externe : la date n'est pas prouvée indépendamment de QAIROS")
    return {"ok": not problems, "problems": problems, "warnings": warnings, "anchors": anchors}


def token_b64(token: bytes | None) -> str | None:
    return base64.b64encode(token).decode() if token else None
