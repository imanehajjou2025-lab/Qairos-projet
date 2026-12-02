"""Export CBOM au format CycloneDX 1.6 (JSON) — règle 7.5.

Composants : les actifs (type device / application / platform) et les éléments cryptographiques
(`cryptographic-asset` : algorithmes, protocoles, certificats) ; les dépendances relient chaque
actif à sa cryptographie. Les propriétés `qairos:*` portent la classification post-quantique.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__
from app.models import Asset, AssetType, CryptoAsset, Organization
from app.services.crypto.classify import CryptoUsage, PqcStatus

ASSET_COMPONENT_TYPE = {
    AssetType.APP: "application",
    AssetType.CLOUD: "platform",
}
PRIMITIVE = {
    CryptoUsage.KEY_EXCHANGE: "key-agree",
    CryptoUsage.SIGNATURE: "signature",
    CryptoUsage.ENCRYPTION: "ae",
    CryptoUsage.HASH: "hash",
}
FUNCTIONS = {
    CryptoUsage.KEY_EXCHANGE: ["keygen", "keyderive"],
    CryptoUsage.SIGNATURE: ["sign", "verify"],
    CryptoUsage.ENCRYPTION: ["encrypt", "decrypt"],
    CryptoUsage.HASH: ["digest"],
}


def _primitive(c: CryptoAsset) -> str:
    name = c.algorithm.upper()
    if c.usage == CryptoUsage.KEY_EXCHANGE and ("MLKEM" in name.replace("-", "") or "KEM" in name):
        return "kem"
    if c.usage == CryptoUsage.KEY_EXCHANGE and name in ("RSA",):
        return "pke"
    if c.usage == CryptoUsage.ENCRYPTION and ("CBC" in name or "CTR" in name):
        return "block-cipher"
    if c.usage == CryptoUsage.HASH and name.startswith("HMAC"):
        return "mac"
    return PRIMITIVE.get(c.usage, "other")


def _properties(c: CryptoAsset) -> list[dict[str, str]]:
    props = [
        {"name": "qairos:usage", "value": c.usage.value},
        {"name": "qairos:quantum_vulnerable", "value": str(c.quantum_vulnerable).lower()},
        {"name": "qairos:pqc_status", "value": c.pqc_status.value},
        {"name": "qairos:target", "value": f"{c.target}:{c.port}" if c.port else c.target},
        {"name": "qairos:first_seen", "value": c.first_seen.isoformat()},
        {"name": "qairos:last_seen", "value": c.last_seen.isoformat()},
    ]
    if c.classical_weakness:
        props.append({"name": "qairos:classical_weakness", "value": c.classical_weakness})
    return props


def _crypto_component(c: CryptoAsset) -> dict[str, Any]:
    ref = f"crypto:{c.id}"
    size = f"-{c.key_size}" if c.key_size else ""
    base: dict[str, Any] = {
        "type": "cryptographic-asset",
        "bom-ref": ref,
        "name": f"{c.algorithm}{size}",
        "properties": _properties(c),
    }
    if c.usage == CryptoUsage.PROTOCOL:
        version = c.algorithm.removeprefix("TLSv")
        proto: dict[str, Any] = {"type": c.protocol if c.protocol in ("tls", "ssh") else "other"}
        if c.protocol == "tls":
            proto["version"] = version
            suites = (c.details or {}).get("cipher_suites") or []
            if suites:
                proto["cipherSuites"] = [{"name": s} for s in suites]
        base["cryptoProperties"] = {"assetType": "protocol", "protocolProperties": proto}
        return base

    algorithm: dict[str, Any] = {
        "primitive": _primitive(c),
        "cryptoFunctions": FUNCTIONS.get(c.usage, ["other"]),
        "nistQuantumSecurityLevel": c.nist_quantum_level or 0,
    }
    if c.key_size:
        algorithm["parameterSetIdentifier"] = str(c.key_size)
    if c.curve:
        algorithm["curve"] = c.curve
    base["cryptoProperties"] = {"assetType": "algorithm", "algorithmProperties": algorithm}
    return base


def _certificate_component(c: CryptoAsset) -> dict[str, Any] | None:
    cert = c.certificate or {}
    if not cert:
        return None
    props: dict[str, Any] = {
        "subjectName": cert.get("subject", ""),
        "issuerName": cert.get("issuer", ""),
        "signatureAlgorithmRef": f"crypto:{c.id}",
        "subjectPublicKeyRef": f"crypto:{c.id}",
        "certificateFormat": "X.509",
    }
    for src, dst in (("not_before", "notValidBefore"), ("not_after", "notValidAfter")):
        if cert.get(src):
            props[dst] = cert[src]
    return {
        "type": "cryptographic-asset",
        "bom-ref": f"certificate:{c.id}",
        "name": f"Certificat {cert.get('subject', c.target)}",
        "cryptoProperties": {"assetType": "certificate", "certificateProperties": props},
        "properties": [
            {"name": "qairos:sha256_fingerprint", "value": cert.get("sha256_fingerprint", "")},
            {"name": "qairos:pqc_status", "value": c.pqc_status.value},
        ],
    }


def build_cbom(db: Session, org_id: uuid.UUID, asset_id: uuid.UUID | None = None) -> dict[str, Any]:
    org = db.get(Organization, org_id)
    stmt = select(CryptoAsset).where(CryptoAsset.org_id == org_id, CryptoAsset.retired_at.is_(None))
    if asset_id is not None:
        stmt = stmt.where(CryptoAsset.asset_id == asset_id)
    cryptos = list(db.scalars(stmt.order_by(CryptoAsset.target, CryptoAsset.usage)))
    asset_ids = {c.asset_id for c in cryptos if c.asset_id}
    assets = (
        {a.id: a for a in db.scalars(select(Asset).where(Asset.id.in_(asset_ids)))}
        if asset_ids
        else {}
    )

    components: list[dict[str, Any]] = []
    for asset in sorted(assets.values(), key=lambda a: a.name):
        components.append(
            {
                "type": ASSET_COMPONENT_TYPE.get(asset.type, "device"),
                "bom-ref": f"asset:{asset.id}",
                "name": asset.name,
                "properties": [
                    {"name": "qairos:asset_type", "value": asset.type.value},
                    {"name": "qairos:criticality", "value": str(asset.criticality)},
                    {"name": "qairos:dgssi_level", "value": str(asset.dgssi_level)},
                ],
            }
        )
    depends: dict[str, list[str]] = {}
    for c in cryptos:
        components.append(_crypto_component(c))
        refs = [f"crypto:{c.id}"]
        cert = _certificate_component(c)
        if cert:
            components.append(cert)
            refs.append(cert["bom-ref"])
        if c.asset_id in assets:
            depends.setdefault(f"asset:{c.asset_id}", []).extend(refs)

    summary = {
        "total": len(cryptos),
        "quantum_vulnerable": sum(c.quantum_vulnerable for c in cryptos),
        "hybrid": sum(c.pqc_status == PqcStatus.HYBRID for c in cryptos),
        "pqc": sum(c.pqc_status == PqcStatus.PQC for c in cryptos),
    }
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(UTC).replace(microsecond=0).isoformat(),
            "tools": {
                "components": [{"type": "application", "name": "QAIROS", "version": __version__}]
            },
            "component": {
                "type": "application",
                "bom-ref": f"organization:{org_id}",
                "name": f"Inventaire cryptographique — {org.name if org else org_id}",
            },
            "properties": [
                {"name": f"qairos:summary:{key}", "value": str(value)}
                for key, value in summary.items()
            ],
        },
        "components": components,
        "dependencies": [
            {"ref": ref, "dependsOn": sorted(set(targets))} for ref, targets in depends.items()
        ],
    }
