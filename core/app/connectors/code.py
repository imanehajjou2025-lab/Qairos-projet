"""Analyse simple du code source par expressions régulières (sans exécution).

Le contenu analysé est une donnée non fiable : il est seulement lu, jamais exécuté, extrait
sur disque ou interprété. Les archives ZIP sont lues en mémoire avec des limites strictes.
"""

import io
import re
import zipfile
from dataclasses import dataclass

from app.services.crypto.classify import CryptoUsage
from app.services.crypto.normalize import Finding

MAX_UPLOAD = 5 * 1024 * 1024
MAX_UNCOMPRESSED = 50 * 1024 * 1024
MAX_FILE = 1024 * 1024
MAX_FILES = 2000
TEXT_EXTENSIONS = {
    ".py",
    ".java",
    ".kt",
    ".js",
    ".ts",
    ".go",
    ".rs",
    ".c",
    ".h",
    ".cpp",
    ".cs",
    ".php",
    ".rb",
    ".swift",
    ".scala",
    ".conf",
    ".cfg",
    ".ini",
    ".yaml",
    ".yml",
    ".json",
    ".xml",
    ".properties",
    ".toml",
    ".env.example",
    ".sh",
    ".tf",
}


class CodeScanError(ValueError):
    pass


@dataclass(frozen=True)
class Rule:
    pattern: re.Pattern[str]
    algorithm: str
    usage: CryptoUsage
    key_size_group: int | None = None


def _r(expr: str) -> re.Pattern[str]:
    return re.compile(expr, re.IGNORECASE)


RULES: list[Rule] = [
    # Clé publique vulnérable au quantique
    Rule(
        _r(r"rsa\.generate_private_key\([^)]*key_size\s*=\s*(\d{3,5})"),
        "RSA",
        CryptoUsage.SIGNATURE,
        1,
    ),
    Rule(_r(r"RSA\.generate\(\s*(\d{3,5})"), "RSA", CryptoUsage.SIGNATURE, 1),
    Rule(_r(r"KeyPairGenerator\.getInstance\(\s*\"RSA\""), "RSA", CryptoUsage.SIGNATURE),
    Rule(_r(r"genrsa\s+(?:-\S+\s+)*(\d{3,5})"), "RSA", CryptoUsage.SIGNATURE, 1),
    Rule(
        _r(r"ec\.generate_private_key|KeyPairGenerator\.getInstance\(\s*\"EC\""),
        "ECDSA",
        CryptoUsage.SIGNATURE,
    ),
    Rule(
        _r(r"Ed25519PrivateKey|ed25519\.GenerateKey|\"Ed25519\""), "Ed25519", CryptoUsage.SIGNATURE
    ),
    Rule(_r(r"X25519PrivateKey|curve25519|\"X25519\""), "X25519", CryptoUsage.KEY_EXCHANGE),
    Rule(_r(r"\bECDH\b|KeyAgreement\.getInstance\(\s*\"ECDH\""), "ECDH", CryptoUsage.KEY_EXCHANGE),
    Rule(_r(r"\bDiffieHellman\b|dh\.generate_parameters"), "DH", CryptoUsage.KEY_EXCHANGE),
    # Post-quantique
    Rule(
        _r(r"ML[-_]?KEM[-_]?(512|768|1024)|Kyber(512|768|1024)"), "ML-KEM", CryptoUsage.KEY_EXCHANGE
    ),
    Rule(_r(r"ML[-_]?DSA[-_]?(44|65|87)|Dilithium[235]"), "ML-DSA", CryptoUsage.SIGNATURE),
    Rule(_r(r"SLH[-_]?DSA|SPHINCS"), "SLH-DSA", CryptoUsage.SIGNATURE),
    Rule(_r(r"X25519MLKEM768"), "X25519MLKEM768", CryptoUsage.KEY_EXCHANGE),
    # Faiblesses classiques
    Rule(
        _r(r"\bMD5\b|hashlib\.md5|MessageDigest\.getInstance\(\s*\"MD5\""), "MD5", CryptoUsage.HASH
    ),
    Rule(
        _r(r"hashlib\.sha1|MessageDigest\.getInstance\(\s*\"SHA-?1\"|\bSHA1\b"),
        "SHA-1",
        CryptoUsage.HASH,
    ),
    Rule(_r(r"\bDESede\b|TripleDES|\b3DES\b|DES3\.new"), "3DES", CryptoUsage.ENCRYPTION),
    Rule(_r(r"\bRC4\b|ARC4"), "RC4", CryptoUsage.ENCRYPTION),
    Rule(_r(r"AES/ECB|MODE_ECB|modes\.ECB"), "AES-ECB", CryptoUsage.ENCRYPTION),
    Rule(
        _r(r"TLSv1(?:\.0)?(?![.\d_])|TLSv1[._]1(?!\d)|PROTOCOL_TLSv1(?!_2)"),
        "TLSv1.0/1.1",
        CryptoUsage.PROTOCOL,
    ),
]


def _is_text_name(name: str) -> bool:
    lower = name.lower()
    return any(lower.endswith(ext) for ext in TEXT_EXTENSIONS)


def _files(filename: str, content: bytes) -> list[tuple[str, str]]:
    if len(content) > MAX_UPLOAD:
        raise CodeScanError("fichier trop volumineux (5 Mo maximum)")
    if filename.lower().endswith(".zip"):
        try:
            archive = zipfile.ZipFile(io.BytesIO(content))
        except zipfile.BadZipFile:
            raise CodeScanError("archive ZIP illisible") from None
        entries = [e for e in archive.infolist() if not e.is_dir()]
        if len(entries) > MAX_FILES:
            raise CodeScanError(f"archive trop grande (plus de {MAX_FILES} fichiers)")
        if sum(e.file_size for e in entries) > MAX_UNCOMPRESSED:
            raise CodeScanError("archive trop volumineuse une fois décompressée (50 Mo maximum)")
        out = []
        for entry in entries:
            if entry.file_size > MAX_FILE or not _is_text_name(entry.filename):
                continue
            data = archive.read(entry)[:MAX_FILE]
            out.append((entry.filename, data.decode("utf-8", errors="replace")))
        return out
    return [(filename, content[:MAX_FILE].decode("utf-8", errors="replace"))]


def scan_code(filename: str, content: bytes) -> list[Finding]:
    found: dict[tuple[str, str, str, int | None], Finding] = {}
    for path, text in _files(filename, content):
        for line_no, line in enumerate(text.splitlines(), start=1):
            for rule in RULES:
                match = rule.pattern.search(line)
                if not match:
                    continue
                size = None
                if rule.key_size_group and match.group(rule.key_size_group):
                    size = int(match.group(rule.key_size_group))
                algorithm = rule.algorithm
                if algorithm in ("ML-KEM", "ML-DSA"):
                    level = next((g for g in match.groups() if g), None)
                    if level:
                        algorithm = f"{algorithm}-{level}"
                finding = Finding("code", rule.usage, algorithm, key_size=size)
                current = found.setdefault(finding.identity, finding)
                occurrences = current.details.setdefault("occurrences", [])
                if len(occurrences) < 50:
                    occurrences.append({"file": path, "line": line_no})
    return list(found.values())
