"""Signature ML-DSA-65 (FIPS 204) du registre.

Deux moteurs interchangeables (même graine → même clé publique, signatures mutuellement valides ;
voir `docs/LEDGER_KEYS_AND_ANCHORING.md` et les tests d'interopérabilité) :
- **`cryptography`** (PyCA, adossé à OpenSSL ≥ 3.5, maintenu) : seul moteur admis en production ;
- **`dilithium-py`** (Python pur, non audité, sensible aux canaux auxiliaires) : développement et
  tests uniquement ; refusé quand `ENVIRONMENT=prod`.

La clé privée est la **graine de 32 octets** (FIPS 204, ξ) : portable entre moteurs, facile à
sauvegarder. Elle est stockée dans un fichier 0600 par clé (jamais en base, jamais dans l'API).
"""

import os
import uuid
from pathlib import Path

from app.config import get_settings

ALGORITHM = "ML-DSA-65"
SEED_SIZE = 32


class SignerUnavailableError(RuntimeError):
    pass


def backend_name() -> str:
    try:
        from cryptography.hazmat.primitives.asymmetric import mldsa  # noqa: F401

        return "cryptography"
    except ImportError:
        return "dilithium-py"


def production_ready() -> bool:
    return backend_name() == "cryptography"


def _check_allowed() -> None:
    if get_settings().environment == "prod" and not production_ready():
        raise SignerUnavailableError(
            "Moteur ML-DSA non autorisé en production : installez l'extra « pqc » "
            "(cryptography >= 51 avec OpenSSL >= 3.5). dilithium-py est réservé au développement."
        )


def _from_seed(seed: bytes) -> tuple[bytes, object]:
    """Renvoie (clé publique, objet de signature propre au moteur) pour une graine."""
    _check_allowed()
    if backend_name() == "cryptography":
        from cryptography.hazmat.primitives import serialization as s
        from cryptography.hazmat.primitives.asymmetric import mldsa

        key = mldsa.MLDSA65PrivateKey.from_seed_bytes(seed)
        return key.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw), key
    from dilithium_py.ml_dsa import ML_DSA_65

    public, secret = ML_DSA_65.key_derive(seed)
    return public, secret


def new_seed() -> bytes:
    return os.urandom(SEED_SIZE)


def public_from_seed(seed: bytes) -> bytes:
    return _from_seed(seed)[0]


def _keygen() -> tuple[bytes, bytes]:
    """(clé publique, graine) d'une nouvelle paire."""
    seed = new_seed()
    return public_from_seed(seed), seed


def sign(seed: bytes, message: bytes) -> bytes:
    _, handle = _from_seed(seed)
    if backend_name() == "cryptography":
        return handle.sign(message)  # type: ignore[attr-defined]
    from dilithium_py.ml_dsa import ML_DSA_65

    return ML_DSA_65.sign(handle, message)


def verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    try:
        _check_allowed()
        if backend_name() == "cryptography":
            from cryptography.hazmat.primitives.asymmetric import mldsa

            mldsa.MLDSA65PublicKey.from_public_bytes(public_key).verify(signature, message)
            return True
        from dilithium_py.ml_dsa import ML_DSA_65

        return bool(ML_DSA_65.verify(public_key, message, signature))
    except SignerUnavailableError:
        raise
    except Exception:  # noqa: BLE001 - une signature ou une clé mal formée est simplement invalide
        return False


# --- Fichiers de clés privées (une graine par clé) --------------------------------------------


def key_file(org_id: uuid.UUID, key_id: str) -> Path:
    return get_settings().ledger_key_path.parent / f"{org_id}.{key_id[:16]}.key"


def write_seed(org_id: uuid.UUID, key_id: str, seed: bytes) -> None:
    """Écriture en création exclusive, mode 0600 : on n'écrase jamais une clé existante."""
    path = key_file(org_id, key_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(seed)


def load_seed(org_id: uuid.UUID, key_id: str) -> bytes:
    seed = key_file(org_id, key_id).read_bytes()
    if len(seed) != SEED_SIZE:
        raise SignerUnavailableError(
            "Fichier de clé privée corrompu (graine de 32 octets attendue)"
        )
    return seed
