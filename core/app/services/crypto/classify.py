"""Classification cryptographique (règle 7.3 de le brief initial).

| Algorithmes                                          | quantum_vulnerable | pqc_status     |
| RSA, DSA, DH, ECDH, ECDSA, Ed25519, X25519 seuls     | true               | vulnerable     |
| Hybride X25519MLKEM768 (ou équivalent)               | false              | hybrid         |
| ML-KEM, ML-DSA, SLH-DSA                              | false              | pqc            |
| AES-256, SHA-256/384, ChaCha20…                      | false              | not_applicable |
| AES-128, 3DES, SHA-1, TLS < 1.2…                     | faiblesse classique| not_applicable |
"""

import enum
import re
from dataclasses import dataclass

from app.models.collect import Severity


class CryptoUsage(enum.StrEnum):
    KEY_EXCHANGE = "key_exchange"
    SIGNATURE = "signature"
    ENCRYPTION = "encryption"
    HASH = "hash"
    PROTOCOL = "protocol"  # version de protocole (TLS 1.1…), ajout QAIROS


class PqcStatus(enum.StrEnum):
    VULNERABLE = "vulnerable"
    HYBRID = "hybrid"
    PQC = "pqc"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True)
class Classification:
    quantum_vulnerable: bool
    pqc_status: PqcStatus
    classical_weakness: str | None
    severity: Severity
    nist_quantum_level: int | None  # 0 = classique ; 1-5 = niveaux NIST PQC


def _key(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", name.upper())


# Hybrides : un composant post-quantique + un composant classique.
HYBRID = re.compile(r"(MLKEM|KYBER|SNTRUP|NTRU|FRODO|HQC|BIKE)")
HYBRID_CLASSICAL = re.compile(r"(X25519|X448|SECP|P256|P384|P521|CURVE|SM2|ECDH|NISTP)")
PURE_PQC = re.compile(r"^(MLKEM|MLDSA|SLHDSA|SPHINCS|FALCON|FNDSA|KYBER|DILITHIUM)")
QUANTUM_VULNERABLE = re.compile(
    r"^(RSA|SSHRSA|DSA|SSHDSS|DH|DIFFIEHELLMAN|FFDHE|ECDH|ECDHE|ECDSA|ED25519|ED448|SSHED25519|"
    r"SSHED448|X25519|X448|CURVE25519|CURVE448|SECP|SECT|PRIME256|P256|P384|P521|BRAINPOOL|SM2)"
)
# Faiblesses classiques : (motif, message, gravité).
WEAKNESSES: list[tuple[re.Pattern[str], str, Severity]] = [
    (
        re.compile(r"^(SSLV[23]|TLSV10|TLSV1$|TLSV11)"),
        "version de protocole obsolète",
        Severity.HIGH,
    ),
    (re.compile(r"RC4|ARCFOUR"), "RC4 cassé", Severity.HIGH),
    (re.compile(r"(^|[^A-Z])MD5|HMACMD5|^MD5"), "MD5 cassé", Severity.HIGH),
    (
        re.compile(r"3DES|DESEDE|DESCBC3|TRIPLEDES|^DES"),
        "3DES / DES : blocs de 64 bits (Sweet32)",
        Severity.HIGH,
    ),
    (re.compile(r"SHA1(?!\d)|SSHRSA$|HMACSHA1(?!\d)"), "SHA-1 cassé (collisions)", Severity.MEDIUM),
    (re.compile(r"^AES128"), "AES-128 : marge réduite face à Grover (64 bits)", Severity.LOW),
    (re.compile(r"CBC"), "mode CBC (attaques par oracle de bourrage)", Severity.LOW),
]
NIST_LEVEL = [
    (re.compile(r"512|44"), 1),  # ML-KEM-512, ML-DSA-44
    (re.compile(r"768|65"), 3),  # ML-KEM-768, ML-DSA-65
    (re.compile(r"1024|87"), 5),  # ML-KEM-1024, ML-DSA-87
]


def _nist_level(key: str) -> int:
    for pattern, level in NIST_LEVEL:
        if pattern.search(key):
            return level
    return 1


def _weakness(key: str) -> tuple[str, Severity] | None:
    for pattern, message, severity in WEAKNESSES:
        if pattern.search(key):
            return message, severity
    return None


def classify(algorithm: str, usage: CryptoUsage) -> Classification:
    key = _key(algorithm)
    weak = _weakness(key)
    weakness, weak_severity = weak if weak else (None, None)

    if HYBRID.search(key) and HYBRID_CLASSICAL.search(key):
        return Classification(False, PqcStatus.HYBRID, weakness, Severity.INFO, _nist_level(key))
    if PURE_PQC.search(key):
        return Classification(False, PqcStatus.PQC, weakness, Severity.INFO, _nist_level(key))
    if usage in (CryptoUsage.KEY_EXCHANGE, CryptoUsage.SIGNATURE) and QUANTUM_VULNERABLE.search(
        key
    ):
        # Échange de clés : exposé à « collecter maintenant, déchiffrer plus tard ».
        severity = Severity.HIGH if usage == CryptoUsage.KEY_EXCHANGE else Severity.MEDIUM
        if weak_severity == Severity.HIGH:
            severity = Severity.HIGH
        return Classification(True, PqcStatus.VULNERABLE, weakness, severity, 0)
    return Classification(
        False, PqcStatus.NOT_APPLICABLE, weakness, weak_severity or Severity.INFO, None
    )
