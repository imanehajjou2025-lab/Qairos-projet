# ruff: noqa: E501
"""Comparaison pure entre le registre (base) et les enregistrements d'ancrage lus dans les puits
externes (aucun accès base ni réseau : réutilisée par l'outil autonome `qairos-verify`).

Un ancrage « block » = {kind, org_id, block_index, block_hash, merkle_root, key_id, anchored_at} ;
« key » = {kind, org_id, key_id, public_key_sha256, event, at} ; « heartbeat » = {kind, org_id,
head_hash, block_index, at}.
"""

import hashlib
import json
from datetime import datetime, timedelta
from typing import Any

RECORD_VERSION = 1


def canonical(record: dict[str, Any]) -> bytes:
    return json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def record_sha256(record: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(record)).hexdigest()


def compare(
    records: list[dict[str, Any]],
    blocks: list[dict[str, Any]],
    keys: list[dict[str, Any]],
    *,
    now: datetime,
    heartbeat_max_age: timedelta,
) -> dict[str, Any]:
    """`blocks` : {index, block_hash, merkle_root, key_id} ; `keys` : {key_id, public_key_sha256}.

    Détecte : réécriture (bloc différent de celui ancré), troncature (chaîne plus courte que la
    dernière tête ancrée), remplacement de clé (clé ancrée absente ou différente, bloc signé par
    une autre clé que celle ancrée), battement manquant. Renvoie `alerts` (réécriture suspectée)
    et `warnings` (retard, sans conclure à une attaque).
    """
    alerts: list[dict[str, Any]] = []
    warnings: list[str] = []
    by_index = {b["index"]: b for b in blocks}
    anchored_blocks = [r for r in records if r.get("kind") == "block"]
    for r in sorted(anchored_blocks, key=lambda x: x["block_index"]):
        b = by_index.get(r["block_index"])
        if b is None:
            alerts.append({"type": "troncature", "block_index": r["block_index"],
                           "reason": "bloc ancré absent de la chaîne actuelle (blocs supprimés ?)"})  # fmt: skip
        elif b["block_hash"] != r["block_hash"] or b["merkle_root"] != r["merkle_root"]:
            alerts.append({"type": "réécriture", "block_index": r["block_index"],
                           "reason": "le bloc actuel diffère de celui ancré (réécriture suspectée)"})  # fmt: skip
        elif b["key_id"] != r["key_id"]:
            alerts.append({"type": "remplacement_de_clé", "block_index": r["block_index"],
                           "reason": "bloc signé par une autre clé que celle ancrée"})  # fmt: skip
    head_anchored = max((r["block_index"] for r in anchored_blocks), default=None)
    head_now = max(by_index, default=None)
    if head_anchored is not None and (head_now is None or head_now < head_anchored):
        alerts.append({"type": "troncature", "block_index": head_anchored,
                       "reason": f"chaîne plus courte (tête {head_now}) que la dernière tête ancrée ({head_anchored})"})  # fmt: skip
    key_by_id = {k["key_id"]: k for k in keys}
    for r in (x for x in records if x.get("kind") == "key" and x.get("event") == "created"):
        k = key_by_id.get(r["key_id"])
        if k is None:
            alerts.append({"type": "remplacement_de_clé", "key_id": r["key_id"],
                           "reason": "clé ancrée absente du registre (clé remplacée ?)"})  # fmt: skip
        elif k["public_key_sha256"] != r["public_key_sha256"]:
            alerts.append({"type": "remplacement_de_clé", "key_id": r["key_id"],
                           "reason": "clé publique différente de celle ancrée"})  # fmt: skip
    stamps = [datetime.fromisoformat(r["at"]) for r in records
              if r.get("kind") in ("heartbeat", "block") and r.get("at")]  # fmt: skip
    if records and stamps and now - max(stamps) > heartbeat_max_age:
        warnings.append("battement d'ancrage manquant : dernier ancrage trop ancien "
                        "(service d'ancrage arrêté, ou suppression de l'ancrage ?)")  # fmt: skip
    return {"ok": not alerts, "alerts": alerts, "warnings": warnings,
            "anchored_blocks": len(anchored_blocks), "anchored_head": head_anchored,
            "records": len(records)}  # fmt: skip
