"""Interopérabilité ML-DSA-65 : une signature du registre est vérifiée par le binaire openssl
(implémentation indépendante de notre code). Test d'intégration avec un vrai outil externe."""

import os
import shutil
import subprocess  # noqa: S404

import pytest

from app.services import ledger_signer as signer

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl absent")
SPKI_PREFIX = bytes.fromhex("308207b2300b0609608648016503040312038207a100")  # ML-DSA-65


def _verify(tmp_path, pub, msg, sig) -> int:
    (tmp_path / "pub.der").write_bytes(SPKI_PREFIX + pub)
    (tmp_path / "m").write_bytes(msg)
    (tmp_path / "s").write_bytes(sig)
    cmd = ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", "pub.der", "-keyform", "DER",
           "-in", "m", "-sigfile", "s", "-rawin"]  # fmt: skip
    return subprocess.run(cmd, cwd=tmp_path, capture_output=True).returncode  # noqa: S603


def test_ledger_signature_is_verified_by_openssl_cli(tmp_path):
    if subprocess.run(["openssl", "list", "-signature-algorithms"], capture_output=True, text=True).stdout.find("ML-DSA-65") < 0:  # noqa: S603, S607
        pytest.skip("openssl < 3.5 : ML-DSA-65 absent")
    seed, msg = os.urandom(32), os.urandom(32)
    pub, sig = signer.public_from_seed(seed), signer.sign(seed, msg)
    assert _verify(tmp_path, pub, msg, sig) == 0
    bad = bytearray(sig)
    bad[10] ^= 1
    assert _verify(tmp_path, pub, msg, bytes(bad)) != 0  # signature altérée
    assert _verify(tmp_path, pub, b"autre", sig) != 0  # autre message
    assert _verify(tmp_path, signer.public_from_seed(os.urandom(32)), msg, sig) != 0  # autre clé
