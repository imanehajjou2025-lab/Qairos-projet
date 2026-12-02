"""Connecteur TLS : sslyze 7 (API Python) → dictionnaire brut normalisé.

Format brut (testable sans sslyze) :
{
  "host": "lab-pqc", "port": 443,
  "protocols": {"TLSv1.2": ["TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384", ...], ...},
  "groups": {"classical": ["x25519"], "post_quantum": ["X25519MLKEM768"], "ffdh": []},
  "certificate": {"subject", "issuer", "not_before", "not_after", "signature_algorithm",
                  "public_key_algorithm" (RSA|EC|Ed25519|Ed448|DSA), "key_size", "curve",
                  "sha256_fingerprint", "serial_number"} | null
}
"""

from typing import Any

from app.connectors import ScanError
from app.services.scope import normalize_host

PROTOCOL_COMMANDS = {
    "TLSv1.0": "TLS_1_0_CIPHER_SUITES",
    "TLSv1.1": "TLS_1_1_CIPHER_SUITES",
    "TLSv1.2": "TLS_1_2_CIPHER_SUITES",
    "TLSv1.3": "TLS_1_3_CIPHER_SUITES",
}


def _certificate(cert: Any) -> dict[str, Any]:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import dsa, ec, ed448, ed25519, rsa

    key = cert.public_key()
    algorithm, size, curve = "inconnu", None, None
    if isinstance(key, rsa.RSAPublicKey):
        algorithm, size = "RSA", key.key_size
    elif isinstance(key, ec.EllipticCurvePublicKey):
        algorithm, size, curve = "EC", key.key_size, key.curve.name
    elif isinstance(key, ed25519.Ed25519PublicKey):
        algorithm = "Ed25519"
    elif isinstance(key, ed448.Ed448PublicKey):
        algorithm = "Ed448"
    elif isinstance(key, dsa.DSAPublicKey):
        algorithm, size = "DSA", key.key_size
    sig_oid = cert.signature_algorithm_oid
    return {
        "subject": cert.subject.rfc4514_string(),
        "issuer": cert.issuer.rfc4514_string(),
        "not_before": cert.not_valid_before_utc.isoformat(),
        "not_after": cert.not_valid_after_utc.isoformat(),
        "signature_algorithm": getattr(sig_oid, "_name", sig_oid.dotted_string),
        "public_key_algorithm": algorithm,
        "key_size": size,
        "curve": curve,
        "sha256_fingerprint": cert.fingerprint(hashes.SHA256()).hex(),
        "serial_number": format(cert.serial_number, "x"),
    }


def _names(values: Any) -> list[str]:
    return [getattr(v, "value", str(v)) for v in (values or [])]


def scan_tls(host: str, port: int, timeout: int = 10) -> dict[str, Any]:
    host = normalize_host(host)
    if not 1 <= port <= 65535:
        raise ScanError("port invalide")
    try:
        from sslyze import (
            ScanCommand,
            Scanner,
            ServerNetworkConfiguration,
            ServerNetworkLocation,
            ServerScanRequest,
            ServerScanStatusEnum,
        )
    except ImportError:  # pragma: no cover - dépend de l'image
        raise ScanError("sslyze n'est pas installé (image core sans extra « scanners »)") from None

    commands = {ScanCommand.CERTIFICATE_INFO, ScanCommand.SUPPORTED_GROUPS}
    commands |= {getattr(ScanCommand, name) for name in PROTOCOL_COMMANDS.values()}
    try:
        # La résolution DNS a lieu ici : un nom introuvable lève une exception sslyze.
        location = ServerNetworkLocation(hostname=host, port=port)
    except Exception as exc:  # noqa: BLE001 - toute erreur de résolution devient un ScanError
        raise ScanError(f"TLS {host}:{port} : nom introuvable ({type(exc).__name__})") from None
    request = ServerScanRequest(
        server_location=location,
        network_configuration=ServerNetworkConfiguration(
            tls_server_name_indication=host, network_timeout=timeout
        ),
        scan_commands=commands,
    )
    scanner = Scanner(per_server_concurrent_connections_limit=2)
    scanner.queue_scans([request])
    result = next(iter(scanner.get_results()))
    if result.scan_status != ServerScanStatusEnum.COMPLETED or result.scan_result is None:
        trace = result.connectivity_error_trace
        detail = str(trace).splitlines()[-1] if trace else "connexion impossible"
        raise ScanError(f"TLS {host}:{port} injoignable ({detail})")

    scan = result.scan_result
    protocols: dict[str, list[str]] = {}
    for version, command in PROTOCOL_COMMANDS.items():
        attempt = getattr(scan, command.lower())
        if attempt.result is not None:
            protocols[version] = [
                a.cipher_suite.name for a in attempt.result.accepted_cipher_suites
            ]

    groups: dict[str, list[str]] = {"classical": [], "post_quantum": [], "ffdh": []}
    if scan.supported_groups.result is not None:
        g = scan.supported_groups.result
        groups = {
            "classical": _names(g.supported_elliptic_curve_groups),
            "post_quantum": _names(g.supported_post_quantum_groups),
            "ffdh": _names(g.supported_finite_field_dh_groups),
        }

    certificate = None
    info = scan.certificate_info.result
    if info is not None and info.certificate_deployments:
        chain = info.certificate_deployments[0].received_certificate_chain
        if chain:
            certificate = _certificate(chain[0])

    return {
        "host": host,
        "port": port,
        "protocols": protocols,
        "groups": groups,
        "certificate": certificate,
    }
