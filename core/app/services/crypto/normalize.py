"""Normalisation des résultats bruts des connecteurs en constats cryptographiques.

Les formats bruts sont de simples dictionnaires (testables sans les scanners) :
- TLS (connecteur sslyze) : voir `app/connectors/tls.py` ;
- SSH : sortie JSON de `ssh-audit -j` ;
- code : constats produits par `app/connectors/code.py`.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.services.crypto.classify import Classification, CryptoUsage, classify


@dataclass
class Finding:
    protocol: str  # tls | ssh | code
    usage: CryptoUsage
    algorithm: str
    key_size: int | None = None
    curve: str | None = None
    certificate: dict[str, Any] | None = None
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def classification(self) -> Classification:
        return classify(self.algorithm, self.usage)

    @property
    def identity(self) -> tuple[str, str, str, int | None]:
        return (self.protocol, self.usage.value, self.algorithm, self.key_size)

    @property
    def label(self) -> str:
        size = f"-{self.key_size}" if self.key_size else ""
        curve = f" {self.curve}" if self.curve else ""
        return f"{self.algorithm}{size}{curve}"


# --- TLS -------------------------------------------------------------------------

GROUP_NAMES = {
    "x25519": "X25519",
    "x448": "X448",
    "secp256r1": "ECDH P-256",
    "prime256v1": "ECDH P-256",
    "secp384r1": "ECDH P-384",
    "secp521r1": "ECDH P-521",
}
CIPHERS = [
    (re.compile(r"AES_256_GCM"), "AES-256-GCM"),
    (re.compile(r"AES_128_GCM"), "AES-128-GCM"),
    (re.compile(r"AES_256_CBC"), "AES-256-CBC"),
    (re.compile(r"AES_128_CBC"), "AES-128-CBC"),
    (re.compile(r"AES_256_CCM"), "AES-256-CCM"),
    (re.compile(r"AES_128_CCM"), "AES-128-CCM"),
    (re.compile(r"CHACHA20_POLY1305"), "ChaCha20-Poly1305"),
    (re.compile(r"3DES_EDE_CBC"), "3DES-EDE-CBC"),
    (re.compile(r"RC4"), "RC4"),
    (re.compile(r"CAMELLIA_256"), "Camellia-256"),
    (re.compile(r"CAMELLIA_128"), "Camellia-128"),
]
CURVE_NAMES = {"secp256r1": "P-256", "secp384r1": "P-384", "secp521r1": "P-521"}


def _group_name(name: str) -> str:
    if re.match(r"^ffdhe\d+$", name, re.I):
        return f"FFDHE-{name[5:]}"
    return GROUP_NAMES.get(name.lower(), name)


def _suite_mac(name: str) -> str | None:
    if name.startswith("TLS_") and "_WITH_" not in name:
        # TLS 1.3 : le hachage HKDF est indiqué en fin de nom.
        return "SHA-384" if name.endswith("SHA384") else "SHA-256"
    if name.endswith("_SHA"):
        return "HMAC-SHA1"
    if name.endswith("_SHA256"):
        return "HMAC-SHA256"
    if name.endswith("_SHA384"):
        return "HMAC-SHA384"
    if name.endswith("_MD5"):
        return "HMAC-MD5"
    return None


def tls_findings(raw: dict[str, Any]) -> list[Finding]:
    found: dict[tuple[str, str, str, int | None], Finding] = {}

    def add(f: Finding) -> None:
        current = found.get(f.identity)
        if current is None:
            found[f.identity] = f
        else:
            for key, value in f.details.items():
                if isinstance(value, list):
                    merged = current.details.setdefault(key, [])
                    merged.extend(v for v in value if v not in merged)

    cert = raw.get("certificate")
    rsa_kx_size = (
        cert.get("key_size") if cert and cert.get("public_key_algorithm") == "RSA" else None
    )

    for version, suites in (raw.get("protocols") or {}).items():
        if not suites:
            continue
        add(Finding("tls", CryptoUsage.PROTOCOL, version, details={"cipher_suites": list(suites)}))
        for suite in suites:
            if suite.startswith("TLS_RSA_WITH_"):
                add(
                    Finding(
                        "tls",
                        CryptoUsage.KEY_EXCHANGE,
                        "RSA",
                        key_size=rsa_kx_size,
                        details={
                            "note": "échange RSA statique (sans confidentialité persistante)",
                            "cipher_suites": [suite],
                        },
                    )
                )
            for pattern, cipher in CIPHERS:
                if pattern.search(suite):
                    add(
                        Finding(
                            "tls",
                            CryptoUsage.ENCRYPTION,
                            cipher,
                            details={"cipher_suites": [suite]},
                        )
                    )
                    break
            mac = _suite_mac(suite)
            if mac:
                add(Finding("tls", CryptoUsage.HASH, mac, details={"cipher_suites": [suite]}))

    groups = raw.get("groups") or {}
    for name in [*(groups.get("post_quantum") or []), *(groups.get("classical") or [])]:
        add(Finding("tls", CryptoUsage.KEY_EXCHANGE, _group_name(name), details={"group": name}))
    for name in groups.get("ffdh") or []:
        add(Finding("tls", CryptoUsage.KEY_EXCHANGE, _group_name(name), details={"group": name}))

    if cert:
        algo = {"RSA": "RSA", "EC": "ECDSA", "Ed25519": "Ed25519", "Ed448": "Ed448"}.get(
            cert.get("public_key_algorithm", ""), cert.get("public_key_algorithm", "inconnu")
        )
        curve = CURVE_NAMES.get(cert.get("curve") or "", cert.get("curve"))
        add(
            Finding(
                "tls",
                CryptoUsage.SIGNATURE,
                algo,
                key_size=cert.get("key_size") if algo in ("RSA", "DSA") else None,
                curve=curve,
                certificate=cert,
            )
        )
        sig_hash = (cert.get("signature_algorithm") or "").lower()
        for token, name in (
            ("sha1", "SHA-1"),
            ("sha256", "SHA-256"),
            ("sha384", "SHA-384"),
            ("sha512", "SHA-512"),
            ("md5", "MD5"),
        ):
            if token in sig_hash:
                add(
                    Finding(
                        "tls",
                        CryptoUsage.HASH,
                        name,
                        details={"note": f"hachage de la signature du certificat ({sig_hash})"},
                    )
                )
                break
    return list(found.values())


# --- SSH -------------------------------------------------------------------------

SSH_IGNORED = re.compile(r"^(ext-info-|kex-strict-|kex-strict)")
SSH_HOSTKEY_FAMILY = [
    (re.compile(r"^(ssh-rsa|rsa-sha2-)"), "RSA"),
    (re.compile(r"^ssh-dss"), "DSA"),
    (re.compile(r"^ecdsa-sha2-nistp(\d+)"), "ECDSA"),
    (re.compile(r"^ssh-ed25519"), "Ed25519"),
    (re.compile(r"^ssh-ed448"), "Ed448"),
]


def ssh_findings(raw: dict[str, Any]) -> list[Finding]:
    software = (raw.get("banner") or {}).get("software")
    base = {"software": software} if software else {}
    out: list[Finding] = []
    for item in raw.get("kex") or []:
        name = item.get("algorithm", "")
        if name and not SSH_IGNORED.match(name):
            out.append(Finding("ssh", CryptoUsage.KEY_EXCHANGE, name, details=dict(base)))
    for item in raw.get("key") or []:
        name = item.get("algorithm", "")
        if not name:
            continue
        details = {**base, "host_key_algorithm": name}
        size = item.get("keysize")
        curve = None
        algorithm = name
        for pattern, family in SSH_HOSTKEY_FAMILY:
            match = pattern.match(name)
            if match:
                curve = f"P-{match.group(1)}" if family == "ECDSA" else None
                # ssh-rsa = signature RSA avec SHA-1 : on garde le nom pour signaler SHA-1.
                algorithm = name if name == "ssh-rsa" else family
                break
        out.append(
            Finding(
                "ssh",
                CryptoUsage.SIGNATURE,
                algorithm,
                key_size=size if algorithm in ("RSA", "ssh-rsa", "DSA") else None,
                curve=curve,
                details=details,
            )
        )
    for item in raw.get("enc") or []:
        if item.get("algorithm"):
            out.append(
                Finding("ssh", CryptoUsage.ENCRYPTION, item["algorithm"], details=dict(base))
            )
    for item in raw.get("mac") or []:
        if item.get("algorithm"):
            out.append(Finding("ssh", CryptoUsage.HASH, item["algorithm"], details=dict(base)))
    # Dédoublonnage (rsa-sha2-256 et rsa-sha2-512 → une seule clé RSA).
    unique: dict[tuple[str, str, str, int | None], Finding] = {}
    for f in out:
        unique.setdefault(f.identity, f)
    return list(unique.values())
