"""Arbre de Merkle avec séparation de domaine (feuille 0x00, nœud 0x01) : une feuille ne peut
pas être confondue avec un nœud interne. Un nœud sans voisin est remonté tel quel."""

import hashlib


def leaf_hash(sha256_hex: str) -> bytes:
    return hashlib.sha256(b"\x00" + bytes.fromhex(sha256_hex)).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def _levels(leaves: list[bytes]) -> list[list[bytes]]:
    if not leaves:
        raise ValueError("Un bloc doit contenir au moins une entrée")
    levels = [leaves]
    while len(levels[-1]) > 1:
        cur = levels[-1]
        nxt = [_node(cur[i], cur[i + 1]) for i in range(0, len(cur) - 1, 2)]
        if len(cur) % 2:
            nxt.append(cur[-1])
        levels.append(nxt)
    return levels


def merkle_root(sha256_hexes: list[str]) -> str:
    return _levels([leaf_hash(h) for h in sha256_hexes])[-1][0].hex()


def inclusion_proof(sha256_hexes: list[str], index: int) -> list[dict[str, str]]:
    """Chemin de l'entrée `index` jusqu'à la racine : [{"side": "left|right", "hash": hex}]."""
    levels = _levels([leaf_hash(h) for h in sha256_hexes])
    proof: list[dict[str, str]] = []
    pos = index
    for level in levels[:-1]:
        sibling = pos ^ 1
        if sibling < len(level):
            proof.append(
                {"side": "left" if sibling < pos else "right", "hash": level[sibling].hex()}
            )
        pos //= 2
    return proof


def verify_inclusion(sha256_hex: str, proof: list[dict[str, str]], root_hex: str) -> bool:
    current = leaf_hash(sha256_hex)
    for step in proof:
        sibling = bytes.fromhex(step["hash"])
        current = _node(sibling, current) if step["side"] == "left" else _node(current, sibling)
    return current.hex() == root_hex


def block_hash(index: int, prev_hash: str, root: str, created_at_iso: str, org_id: str) -> str:
    """Empreinte du bloc, liée à l'organisation (un bloc ne peut pas être rejoué ailleurs)."""
    data = "|".join([str(index), prev_hash, root, created_at_iso, org_id]).encode()
    return hashlib.sha256(data).hexdigest()
