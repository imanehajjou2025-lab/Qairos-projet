"""Constats cryptographiques → observations (provenance) → inventaire `crypto_assets`."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors import CONNECTOR_VERSION
from app.models import (
    CryptoAsset,
    MatchType,
    Observation,
    ObservationMatch,
    ObservationStatus,
    ObservationType,
)
from app.schemas.collect import ObservationIn
from app.services.crypto.classify import CryptoUsage, PqcStatus
from app.services.crypto.normalize import Finding

USAGE_LABEL = {
    CryptoUsage.KEY_EXCHANGE: "Échange de clés",
    CryptoUsage.SIGNATURE: "Signature / clé publique",
    CryptoUsage.ENCRYPTION: "Chiffrement",
    CryptoUsage.HASH: "Hachage / MAC",
    CryptoUsage.PROTOCOL: "Protocole",
}
STATUS_LABEL = {
    PqcStatus.VULNERABLE: "vulnérable au quantique",
    PqcStatus.HYBRID: "hybride post-quantique",
    PqcStatus.PQC: "post-quantique",
    PqcStatus.NOT_APPLICABLE: "non concerné par Shor",
}


def identifier(finding: Finding) -> str:
    size = f"-{finding.key_size}" if finding.key_size else ""
    return f"{finding.protocol}:{finding.usage.value}:{finding.algorithm}{size}".lower()


def to_observation(
    finding: Finding,
    target: str,
    port: int | None,
    source_tool: str,
    raw_ref: str | None = None,
    sha256: str | None = None,
) -> ObservationIn:
    c = finding.classification
    title = f"{USAGE_LABEL[finding.usage]} {finding.label} ({STATUS_LABEL[c.pqc_status]})"
    if c.classical_weakness:
        title += f" — {c.classical_weakness}"
    normalized: dict[str, Any] = {
        "protocol": finding.protocol,
        "usage": finding.usage.value,
        "algorithm": finding.algorithm,
        "key_size": finding.key_size,
        "curve": finding.curve,
        "quantum_vulnerable": c.quantum_vulnerable,
        "pqc_status": c.pqc_status.value,
        "classical_weakness": c.classical_weakness,
        "nist_quantum_level": c.nist_quantum_level,
        "details": finding.details,
    }
    if finding.certificate:
        normalized["certificate"] = finding.certificate
    return ObservationIn(
        source_tool=source_tool,
        connector_version=CONNECTOR_VERSION,
        type=ObservationType.CRYPTO,
        target=target,
        port=port,
        identifier=identifier(finding),
        title=title[:300],
        severity=c.severity,
        confidence="high",
        normalized=normalized,
        raw_ref=raw_ref,
        sha256=sha256,
    )


def confirmed_asset(db: Session, observation_id: uuid.UUID) -> uuid.UUID | None:
    return db.scalar(
        select(ObservationMatch.asset_id)
        .where(
            ObservationMatch.observation_id == observation_id,
            ObservationMatch.match_type == MatchType.CONFIRMED,
        )
        .order_by(ObservationMatch.created_at)
        .limit(1)
    )


def sync_inventory(
    db: Session,
    org_id: uuid.UUID,
    target: str,
    port: int | None,
    protocol: str,
    pairs: list[tuple[Finding, Observation]],
    retire_missing: bool = True,
) -> dict[str, int]:
    """Met à jour l'inventaire d'une cible après un scan réussi.

    Les éléments qui ne sont plus vus sont « retirés » (date de retrait) et leur observation
    passe à « resolved » : c'est la trace de la migration, rien n'est supprimé.
    """
    now = datetime.now(UTC)
    current = {
        (c.usage.value, c.algorithm, c.key_size): c
        for c in db.scalars(
            select(CryptoAsset).where(
                CryptoAsset.org_id == org_id,
                CryptoAsset.target == target,
                CryptoAsset.port.is_not_distinct_from(port),
                CryptoAsset.protocol == protocol,
                CryptoAsset.retired_at.is_(None),
            )
        )
    }
    counts = {"created": 0, "updated": 0, "retired": 0}
    seen: set[tuple[str, str, int | None]] = set()
    for finding, obs in pairs:
        c = finding.classification
        key = (finding.usage.value, finding.algorithm, finding.key_size)
        seen.add(key)
        values = {
            "observation_id": obs.id,
            "asset_id": confirmed_asset(db, obs.id),
            "curve": finding.curve,
            "certificate": finding.certificate,
            "quantum_vulnerable": c.quantum_vulnerable,
            "pqc_status": c.pqc_status,
            "classical_weakness": c.classical_weakness,
            "nist_quantum_level": c.nist_quantum_level,
            "details": finding.details,
            "last_seen": now,
        }
        crypto = current.get(key)
        if crypto is None:
            db.add(
                CryptoAsset(
                    org_id=org_id,
                    target=target,
                    port=port,
                    protocol=protocol,
                    usage=finding.usage,
                    algorithm=finding.algorithm,
                    key_size=finding.key_size,
                    first_seen=now,
                    **values,
                )
            )
            counts["created"] += 1
        else:
            for field, value in values.items():
                setattr(crypto, field, value)
            counts["updated"] += 1
    if retire_missing:
        for key, crypto in current.items():
            if key not in seen:
                crypto.retired_at = now
                counts["retired"] += 1
                if crypto.observation_id:
                    obs = db.get(Observation, crypto.observation_id)
                    if obs is not None and obs.status == ObservationStatus.OPEN:
                        obs.status = ObservationStatus.RESOLVED
    db.flush()
    return counts


def link_confirmed_observation(db: Session, observation_id: uuid.UUID, asset_id: uuid.UUID) -> None:
    """Après confirmation d'un rattachement par l'analyste : l'inventaire suit."""
    for crypto in db.scalars(
        select(CryptoAsset).where(
            CryptoAsset.observation_id == observation_id, CryptoAsset.asset_id.is_(None)
        )
    ):
        crypto.asset_id = asset_id
