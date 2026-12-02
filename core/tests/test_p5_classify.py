"""P5 — classification (règle 7.3), normaliseurs sur captures réelles, analyse du code."""

import io
import json
import zipfile
from pathlib import Path

import pytest

from app.connectors.code import CodeScanError, scan_code
from app.models import Severity
from app.services.crypto.classify import CryptoUsage, PqcStatus, classify
from app.services.crypto.normalize import ssh_findings, tls_findings

FIXTURES = Path(__file__).parent / "fixtures"
KX, SIG, ENC, HASH, PROTO = (
    CryptoUsage.KEY_EXCHANGE,
    CryptoUsage.SIGNATURE,
    CryptoUsage.ENCRYPTION,
    CryptoUsage.HASH,
    CryptoUsage.PROTOCOL,
)


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("algorithm", "usage", "vulnerable", "status", "severity", "weak"),
    [
        ("RSA", KX, True, PqcStatus.VULNERABLE, Severity.HIGH, False),
        ("RSA", SIG, True, PqcStatus.VULNERABLE, Severity.MEDIUM, False),
        ("ECDSA", SIG, True, PqcStatus.VULNERABLE, Severity.MEDIUM, False),
        ("Ed25519", SIG, True, PqcStatus.VULNERABLE, Severity.MEDIUM, False),
        ("X25519", KX, True, PqcStatus.VULNERABLE, Severity.HIGH, False),
        ("ECDH P-256", KX, True, PqcStatus.VULNERABLE, Severity.HIGH, False),
        ("FFDHE-2048", KX, True, PqcStatus.VULNERABLE, Severity.HIGH, False),
        ("curve25519-sha256", KX, True, PqcStatus.VULNERABLE, Severity.HIGH, False),
        ("diffie-hellman-group14-sha1", KX, True, PqcStatus.VULNERABLE, Severity.HIGH, True),
        ("ssh-rsa", SIG, True, PqcStatus.VULNERABLE, Severity.MEDIUM, True),
        ("X25519MLKEM768", KX, False, PqcStatus.HYBRID, Severity.INFO, False),
        ("SecP256r1MLKEM768", KX, False, PqcStatus.HYBRID, Severity.INFO, False),
        ("mlkem768x25519-sha256", KX, False, PqcStatus.HYBRID, Severity.INFO, False),
        ("sntrup761x25519-sha512", KX, False, PqcStatus.HYBRID, Severity.INFO, False),
        ("ML-KEM-768", KX, False, PqcStatus.PQC, Severity.INFO, False),
        ("ML-DSA-65", SIG, False, PqcStatus.PQC, Severity.INFO, False),
        ("SLH-DSA", SIG, False, PqcStatus.PQC, Severity.INFO, False),
        ("AES-256-GCM", ENC, False, PqcStatus.NOT_APPLICABLE, Severity.INFO, False),
        ("ChaCha20-Poly1305", ENC, False, PqcStatus.NOT_APPLICABLE, Severity.INFO, False),
        ("SHA-256", HASH, False, PqcStatus.NOT_APPLICABLE, Severity.INFO, False),
        ("AES-128-GCM", ENC, False, PqcStatus.NOT_APPLICABLE, Severity.LOW, True),
        ("3DES-EDE-CBC", ENC, False, PqcStatus.NOT_APPLICABLE, Severity.HIGH, True),
        ("HMAC-SHA1", HASH, False, PqcStatus.NOT_APPLICABLE, Severity.MEDIUM, True),
        ("hmac-sha1", HASH, False, PqcStatus.NOT_APPLICABLE, Severity.MEDIUM, True),
        ("SHA-1", HASH, False, PqcStatus.NOT_APPLICABLE, Severity.MEDIUM, True),
        ("TLSv1.1", PROTO, False, PqcStatus.NOT_APPLICABLE, Severity.HIGH, True),
        ("TLSv1.0", PROTO, False, PqcStatus.NOT_APPLICABLE, Severity.HIGH, True),
        ("TLSv1.2", PROTO, False, PqcStatus.NOT_APPLICABLE, Severity.INFO, False),
        ("TLSv1.3", PROTO, False, PqcStatus.NOT_APPLICABLE, Severity.INFO, False),
    ],
)
def test_classification(
    algorithm: str,
    usage: CryptoUsage,
    vulnerable: bool,
    status: PqcStatus,
    severity: Severity,
    weak: bool,
) -> None:
    c = classify(algorithm, usage)
    assert (c.quantum_vulnerable, c.pqc_status, c.severity) == (vulnerable, status, severity)
    assert (c.classical_weakness is not None) is weak


def test_nist_levels() -> None:
    assert classify("ML-KEM-512", KX).nist_quantum_level == 1
    assert classify("X25519MLKEM768", KX).nist_quantum_level == 3
    assert classify("ML-DSA-87", SIG).nist_quantum_level == 5
    assert classify("RSA", SIG).nist_quantum_level == 0


def _index(findings):  # type: ignore[no-untyped-def]
    return {(f.usage.value, f.algorithm, f.key_size): f.classification for f in findings}


def test_tls_legacy_capture() -> None:
    found = _index(tls_findings(load("tls_lab-legacy.json")))
    # Critère P5 : RSA-2048 détecté vulnérable.
    assert found[("signature", "RSA", 2048)].pqc_status == PqcStatus.VULNERABLE
    assert found[("key_exchange", "RSA", 2048)].quantum_vulnerable  # échange RSA statique
    for group in ("X25519", "ECDH P-256", "ECDH P-384"):
        assert found[("key_exchange", group, None)].pqc_status == PqcStatus.VULNERABLE
    assert ("protocol", "TLSv1.1", None) in found and ("protocol", "TLSv1.2", None) in found
    assert ("protocol", "TLSv1.3", None) not in found
    assert found[("protocol", "TLSv1.1", None)].classical_weakness
    assert found[("hash", "HMAC-SHA1", None)].classical_weakness
    assert not any(c.pqc_status == PqcStatus.HYBRID for c in found.values())


def test_tls_pqc_capture() -> None:
    findings = tls_findings(load("tls_lab-pqc.json"))
    found = _index(findings)
    kex = {k: v for k, v in found.items() if k[0] == "key_exchange"}
    # Critère P5 : l'échange de clés est hybride, et seulement hybride.
    assert list(kex) == [("key_exchange", "X25519MLKEM768", None)]
    assert kex[("key_exchange", "X25519MLKEM768", None)].pqc_status == PqcStatus.HYBRID
    cert = next(f for f in findings if f.usage == CryptoUsage.SIGNATURE)
    assert (cert.algorithm, cert.curve, cert.classification.pqc_status) == (
        "ECDSA",
        "P-256",
        PqcStatus.VULNERABLE,
    )
    assert cert.certificate and cert.certificate["subject"].endswith("CN=lab-pqc")
    assert [k[1] for k in found if k[0] == "protocol"] == ["TLSv1.3"]


def test_ssh_captures() -> None:
    legacy = _index(ssh_findings(load("ssh_lab-legacy.json")))
    assert legacy[("key_exchange", "diffie-hellman-group14-sha1", None)].quantum_vulnerable
    assert legacy[("signature", "RSA", 2048)].pqc_status == PqcStatus.VULNERABLE
    assert legacy[("signature", "ssh-rsa", 2048)].classical_weakness  # SHA-1
    assert not any(k[1].startswith(("ext-info", "kex-strict")) for k in legacy)

    pqc = _index(ssh_findings(load("ssh_lab-pqc.json")))
    kex = {k[1]: v.pqc_status for k, v in pqc.items() if k[0] == "key_exchange"}
    assert kex == {
        "mlkem768x25519-sha256": PqcStatus.HYBRID,
        "sntrup761x25519-sha512": PqcStatus.HYBRID,
    }
    assert pqc[("signature", "Ed25519", None)].pqc_status == PqcStatus.VULNERABLE


PYTHON_SRC = b"""
from cryptography.hazmat.primitives.asymmetric import rsa
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
digest = hashlib.md5(data).hexdigest()
ctx = ssl.SSLContext(ssl.PROTOCOL_TLSv1_2)  # pas une faiblesse
kem = oqs.KeyEncapsulation("ML-KEM-768")
"""
JAVA_SRC = b"""
KeyPairGenerator g = KeyPairGenerator.getInstance("RSA");
Cipher c = Cipher.getInstance("AES/ECB/PKCS5Padding");
SSLContext s = SSLContext.getInstance("TLSv1.1");
"""


def test_code_scan_single_file() -> None:
    found = {(f.algorithm, f.key_size): f for f in scan_code("app.py", PYTHON_SRC)}
    assert set(found) == {("RSA", 2048), ("MD5", None), ("ML-KEM-768", None)}
    assert found[("RSA", 2048)].details["occurrences"] == [{"file": "app.py", "line": 3}]
    assert found[("ML-KEM-768", None)].classification.pqc_status == PqcStatus.PQC


def test_code_scan_zip_and_limits() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("src/app.py", PYTHON_SRC)
        archive.writestr("src/Crypto.java", JAVA_SRC)
        archive.writestr("image.png", b"\x89PNG RSA.generate(1024)")  # ignoré : pas du texte
    found = {f.algorithm for f in scan_code("source.zip", buffer.getvalue())}
    assert {"RSA", "MD5", "ML-KEM-768", "AES-ECB", "TLSv1.0/1.1"} <= found

    with pytest.raises(CodeScanError):
        scan_code("x.zip", b"pas une archive")
    many = io.BytesIO()
    with zipfile.ZipFile(many, "w") as archive:
        for i in range(2001):
            archive.writestr(f"f{i}.py", b"")
    with pytest.raises(CodeScanError):
        scan_code("many.zip", many.getvalue())
