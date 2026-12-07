"""Algorithmes cibles admis pour une migration post-quantique.

Standards visés : FIPS 203 (ML-KEM), FIPS 204 (ML-DSA), FIPS 205 (SLH-DSA) et les échanges
hybrides TLS (classique + ML-KEM). Les algorithmes classiques seuls (RSA, ECDSA, X25519…) ne sont
**pas** une cible de migration. Catégories NIST (1 à 5) : cohérence avec le niveau DGSSI.
"""

import re

_PQC = {
    "ML-KEM-512": 1, "ML-KEM-768": 3, "ML-KEM-1024": 5,  # FIPS 203
    "ML-DSA-44": 2, "ML-DSA-65": 3, "ML-DSA-87": 5,  # FIPS 204
}  # fmt: skip
_SLH = re.compile(r"^SLH-DSA-(SHA2|SHAKE)-(128|192|256)[SF]$")  # FIPS 205
_HYBRID = {
    "X25519MLKEM768": 3,
    "SECP256R1MLKEM768": 3,
    "SECP384R1MLKEM1024": 5,
    "X448MLKEM1024": 5,
}


def _norm(name: str) -> str:
    return re.sub(r"\s+", "", name.strip().upper().replace("_", "-"))


def classify_algorithm(name: str) -> str | None:
    """`pqc`, `hybrid` ou None (non reconnu comme cible post-quantique admise)."""
    n = _norm(name)
    if n in _PQC or _SLH.match(n):
        return "pqc"
    if n.replace("-", "") in _HYBRID:
        return "hybrid"
    return None


def security_category(name: str) -> int | None:
    n = _norm(name)
    if n in _PQC:
        return _PQC[n]
    m = _SLH.match(n)
    if m:
        return {"128": 1, "192": 3, "256": 5}[m.group(2)]
    return _HYBRID.get(n.replace("-", ""))
