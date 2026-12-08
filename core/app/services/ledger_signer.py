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
#
# Protection au repos : avec `LEDGER_KEY_PASSPHRASE` (≥ 16 caractères, fournie à l'exploitation hors
# du volume des clés : secret Docker, variable injectée, coffre), chaque graine est chiffrée
# (scrypt + AES-256-GCM, liée à l'organisation et à la clé par les données associées) : une copie du
# volume `/data/ledger` seule ne donne plus la graine. Format : « QKEY1 » + sel (16) + nonce (12) +
# chiffré. Les fichiers en clair (32 octets, développement) restent lisibles, sauf en production où
# la passphrase est obligatoire et les fichiers en clair sont refusés (`ledger-key-protect` les
# convertit).

MAGIC = b"QKEY1"
_SALT, _NONCE = 16, 12
_KDF_PARAMS = {"n": 2**15, "r": 8, "p": 1}
_kek_cache: dict[tuple[bytes, bytes], bytes] = {}


def _passphrase() -> str | None:
    value = get_settings().ledger_key_passphrase
    secret = value.get_secret_value() if value is not None else ""
    return secret or None  # variable vide = non fournie


def _kek(passphrase: str, salt: bytes) -> bytes:
    import hashlib

    cache_key = (hashlib.sha256(passphrase.encode()).digest(), salt)
    if cache_key not in _kek_cache:  # scrypt est volontairement lent : un calcul par fichier
        _kek_cache[cache_key] = hashlib.scrypt(
            passphrase.encode(), salt=salt, dklen=32, maxmem=128 * 1024 * 1024, **_KDF_PARAMS
        )
    return _kek_cache[cache_key]


def seal_seed(org_id: uuid.UUID, key_id: str, seed: bytes, passphrase: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if len(passphrase) < 16:
        raise SignerUnavailableError("LEDGER_KEY_PASSPHRASE doit comporter au moins 16 caractères")
    salt, nonce = os.urandom(_SALT), os.urandom(_NONCE)
    aad = f"{org_id}:{key_id}".encode()
    return MAGIC + salt + nonce + AESGCM(_kek(passphrase, salt)).encrypt(nonce, seed, aad)


def open_seed(org_id: uuid.UUID, key_id: str, blob: bytes, passphrase: str) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    salt = blob[len(MAGIC) : len(MAGIC) + _SALT]
    nonce = blob[len(MAGIC) + _SALT : len(MAGIC) + _SALT + _NONCE]
    ct = blob[len(MAGIC) + _SALT + _NONCE :]
    try:
        return AESGCM(_kek(passphrase, salt)).decrypt(nonce, ct, f"{org_id}:{key_id}".encode())
    except InvalidTag as exc:
        raise SignerUnavailableError(
            "Passphrase de clé incorrecte ou fichier de clé altéré (LEDGER_KEY_PASSPHRASE)"
        ) from exc


def key_file(org_id: uuid.UUID, key_id: str) -> Path:
    return get_settings().ledger_key_path.parent / f"{org_id}.{key_id[:16]}.key"


def _write_exclusive(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def write_seed(org_id: uuid.UUID, key_id: str, seed: bytes) -> None:
    """Écriture en création exclusive, mode 0600 : on n'écrase jamais une clé existante."""
    passphrase = _passphrase()
    if passphrase is None and get_settings().environment == "prod":
        raise SignerUnavailableError(
            "LEDGER_KEY_PASSPHRASE est obligatoire en production (graine chiffrée au repos)."
        )
    _write_exclusive(
        key_file(org_id, key_id),
        seal_seed(org_id, key_id, seed, passphrase) if passphrase else seed,
    )


def load_seed(org_id: uuid.UUID, key_id: str) -> bytes:
    blob = key_file(org_id, key_id).read_bytes()
    passphrase = _passphrase()
    if blob.startswith(MAGIC):
        if passphrase is None:
            raise SignerUnavailableError(
                "Fichier de clé chiffré : LEDGER_KEY_PASSPHRASE n'est pas fournie."
            )
        seed = open_seed(org_id, key_id, blob, passphrase)
    else:
        if get_settings().environment == "prod":
            raise SignerUnavailableError(
                "Graine en clair refusée en production : exécutez « ledger-key-protect »."
            )
        seed = blob
    if len(seed) != SEED_SIZE:
        raise SignerUnavailableError(
            "Fichier de clé privée corrompu (graine de 32 octets attendue)"
        )
    return seed


def protect_file(org_id: uuid.UUID, key_id: str, passphrase: str) -> str:
    """Chiffre un fichier de graine en clair ; renvoie « protected » ou « already »."""
    path = key_file(org_id, key_id)
    blob = path.read_bytes()
    if blob.startswith(MAGIC):
        return "already"
    if len(blob) != SEED_SIZE:
        raise SignerUnavailableError("Fichier de clé privée corrompu")
    sealed = seal_seed(org_id, key_id, blob, passphrase)
    tmp = path.with_suffix(".key.new")
    _write_exclusive(tmp, sealed)
    if (
        open_seed(org_id, key_id, tmp.read_bytes(), passphrase) != blob
    ):  # relecture avant remplacement
        tmp.unlink()
        raise SignerUnavailableError(
            "Vérification du chiffrement échouée ; fichier d'origine intact"
        )
    os.replace(tmp, path)
    return "protected"
