"""Signature ML-DSA-65 (FIPS 204) du registre.

Moteur : liboqs-python (`oqs`) si présent (image Docker de production), sinon l'implémentation
Python pure `dilithium-py` (même algorithme et mêmes tailles de clés/signatures). La clé privée
reste dans un fichier local hors base (un fichier par organisation), jamais dans la base ni l'API.
"""

import os
import uuid
from pathlib import Path

from app.config import get_settings

ALGORITHM = "ML-DSA-65"


def backend_name() -> str:
    try:
        import oqs  # noqa: F401

        return "liboqs"
    except ImportError:
        return "dilithium-py"


def _keygen() -> tuple[bytes, bytes]:
    if backend_name() == "liboqs":
        import oqs

        with oqs.Signature(ALGORITHM) as signer:
            public = signer.generate_keypair()
            return public, signer.export_secret_key()
    from dilithium_py.ml_dsa import ML_DSA_65

    return ML_DSA_65.keygen()


def sign(secret_key: bytes, message: bytes) -> bytes:
    if backend_name() == "liboqs":
        import oqs

        with oqs.Signature(ALGORITHM, secret_key) as signer:
            return signer.sign(message)
    from dilithium_py.ml_dsa import ML_DSA_65

    return ML_DSA_65.sign(secret_key, message)


def verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    try:
        if backend_name() == "liboqs":
            import oqs

            with oqs.Signature(ALGORITHM) as verifier:
                return bool(verifier.verify(message, signature, public_key))
        from dilithium_py.ml_dsa import ML_DSA_65

        return bool(ML_DSA_65.verify(public_key, message, signature))
    except Exception:  # noqa: BLE001 - une signature mal formée est simplement invalide
        return False


def key_path(org_id: uuid.UUID) -> Path:
    return get_settings().ledger_key_path.parent / f"{org_id}.key"


def create_keypair(org_id: uuid.UUID) -> bytes:
    """Génère la paire, écrit la clé privée (0600, création exclusive) et renvoie la publique."""
    public, secret = _keygen()
    path = key_path(org_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(secret)
    return public


def load_secret(org_id: uuid.UUID) -> bytes:
    return key_path(org_id).read_bytes()
