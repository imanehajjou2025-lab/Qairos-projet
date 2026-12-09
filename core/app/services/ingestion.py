"""Ingestion des observations : périmètre, déduplication, provenance, rattachement (règle 7.1)."""

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deps import get_in_org
from app.errors import unprocessable
from app.models import (
    Asset,
    MatchType,
    Observation,
    ObservationMatch,
    ObservationSighting,
    ObservationStatus,
    Scope,
    User,
)
from app.schemas.collect import IngestItem, IngestResult, MatchOut, ObservationBatch, ObservationIn
from app.services import audit
from app.services.matching import find_candidates
from app.services.scope import check_target


def dedup_key(item: ObservationIn) -> str:
    parts = [
        item.source_tool,
        item.type.value,
        item.target,
        str(item.port or ""),
        item.identifier.lower(),
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def active_assets(db: Session, org_id: uuid.UUID) -> list[Asset]:
    return list(db.scalars(select(Asset).where(Asset.org_id == org_id, Asset.archived.is_(False))))


def auto_match(db: Session, obs: Observation, assets: list[Asset]) -> None:
    """Ajoute les rattachements automatiques manquants, sans toucher aux décisions humaines."""
    existing = {
        m.asset_id: m
        for m in db.scalars(
            select(ObservationMatch).where(ObservationMatch.observation_id == obs.id)
        )
    }
    has_confirmed = any(m.match_type == MatchType.CONFIRMED for m in existing.values())
    for candidate in find_candidates(obs.target, assets):
        if candidate.asset_id in existing:
            continue  # déjà rattaché, incertain ou rejeté par un analyste
        if has_confirmed and candidate.match_type == MatchType.UNCERTAIN:
            continue
        db.add(
            ObservationMatch(
                org_id=obs.org_id,
                observation_id=obs.id,
                asset_id=candidate.asset_id,
                match_type=candidate.match_type,
                reason=candidate.reason,
            )
        )


def matches_out(db: Session, observation_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[MatchOut]]:
    if not observation_ids:
        return {}
    rows = db.execute(
        select(ObservationMatch, Asset.name)
        .join(Asset, Asset.id == ObservationMatch.asset_id)
        .where(ObservationMatch.observation_id.in_(observation_ids))
        .order_by(ObservationMatch.match_type, Asset.name)
    )
    out: dict[uuid.UUID, list[MatchOut]] = {}
    for match, asset_name in rows:
        out.setdefault(match.observation_id, []).append(
            MatchOut(
                asset_id=match.asset_id,
                asset_name=asset_name,
                match_type=match.match_type,
                reason=match.reason,
                decided_by=match.decided_by,
                decided_at=match.decided_at,
            )
        )
    return out


def load_active_scope(db: Session, scope_id: uuid.UUID, org_id: uuid.UUID) -> Scope:
    scope = get_in_org(db, Scope, scope_id, org_id)
    if not scope.active:
        raise unprocessable(f"Le périmètre « {scope.name} » est inactif")
    return scope


def ensure_in_scope(scope: Scope, targets: list[str]) -> None:
    """Refuse (422) si une seule cible est hors périmètre ou exclue."""
    rejected = []
    for index, target in enumerate(targets):
        decision = check_target(scope.targets, scope.exclusions, target)
        if not decision.allowed:
            rejected.append({"index": index, "target": target, "reason": decision.reason})
    if rejected:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": (
                    f"Lot refusé : {len(rejected)} cible(s) hors du périmètre « {scope.name} »"
                ),
                "rejected": rejected,
            },
        )


@dataclass
class StoreResult:
    created: int = 0
    updated: int = 0
    items: list[tuple[int, Observation, str]] = field(default_factory=list)


CHUNK = 500  # taille des lots pour les requêtes IN (volumes : milliers d'observations)


def _batched(values: list, size: int = CHUNK):
    for start in range(0, len(values), size):
        yield values[start : start + size]


def store_observations(
    db: Session, user: User, items: list[ObservationIn], scope_id: uuid.UUID | None
) -> StoreResult:
    """Déduplication, provenance et rattachement automatique (le périmètre est vérifié avant).

    Traitement par lots : observations et rattachements existants lus en quelques requêtes, un seul
    `flush` à la fin, identifiants attribués côté application, candidats mémorisés par cible.
    Le comportement est identique à un traitement ligne à ligne."""
    now = datetime.now(UTC)
    assets = active_assets(db, user.org_id)
    keys = [dedup_key(item) for item in items]
    seen: dict[str, Observation] = {}
    for chunk in _batched(sorted(set(keys))):
        for found in db.scalars(
            select(Observation).where(
                Observation.org_id == user.org_id, Observation.dedup_key.in_(chunk)
            )
        ):
            seen[found.dedup_key] = found
    known_matches: dict[uuid.UUID, dict[uuid.UUID, ObservationMatch]] = {}
    for chunk in _batched([o.id for o in seen.values()]):
        for m in db.scalars(
            select(ObservationMatch).where(ObservationMatch.observation_id.in_(chunk))
        ):
            known_matches.setdefault(m.observation_id, {})[m.asset_id] = m
    candidates: dict[str, list] = {}
    result = StoreResult()

    for index, (item, key) in enumerate(zip(items, keys, strict=True)):
        observed = item.observed_at or now
        obs = seen.get(key)
        if obs is None:
            obs = Observation(
                id=uuid.uuid4(),
                org_id=user.org_id,
                dedup_key=key,
                source_tool=item.source_tool,
                connector_version=item.connector_version,
                type=item.type,
                target=item.target,
                port=item.port,
                identifier=item.identifier,
                title=item.title,
                severity=item.severity,
                confidence=item.confidence,
                normalized=item.normalized,
                raw_ref=item.raw_ref,
                sha256=item.sha256,
                first_seen=observed,
                last_seen=observed,
                scope_id=scope_id,
            )
            db.add(obs)
            outcome = "created"
            result.created += 1
        else:
            outcome = "updated"
            result.updated += 1
            obs.first_seen = min(obs.first_seen, observed)
            if observed >= obs.last_seen:
                # Observation la plus récente : elle donne l'état courant.
                obs.last_seen = observed
                obs.connector_version = item.connector_version
                obs.severity = item.severity
                obs.confidence = item.confidence
                obs.title = item.title
                obs.normalized = item.normalized
                obs.raw_ref = item.raw_ref
                obs.sha256 = item.sha256
                obs.scope_id = scope_id
                if obs.status == ObservationStatus.RESOLVED:
                    obs.status = ObservationStatus.OPEN  # revue après correction : régression
        seen[key] = obs
        # Provenance : chaque réception est conservée, jamais écrasée.
        db.add(
            ObservationSighting(
                org_id=user.org_id,
                observation_id=obs.id,
                source_tool=item.source_tool,
                connector_version=item.connector_version,
                observed_at=observed,
                raw_ref=item.raw_ref,
                sha256=item.sha256,
                scope_id=scope_id,
                ingested_by=user.id,
            )
        )
        existing = known_matches.setdefault(obs.id, {})
        if obs.target not in candidates:
            candidates[obs.target] = find_candidates(obs.target, assets)
        has_confirmed = any(m.match_type == MatchType.CONFIRMED for m in existing.values())
        for candidate in candidates[obs.target]:
            if candidate.asset_id in existing:
                continue  # déjà rattaché, incertain ou rejeté par un analyste
            if has_confirmed and candidate.match_type == MatchType.UNCERTAIN:
                continue
            match = ObservationMatch(
                org_id=obs.org_id,
                observation_id=obs.id,
                asset_id=candidate.asset_id,
                match_type=candidate.match_type,
                reason=candidate.reason,
            )
            db.add(match)
            existing[candidate.asset_id] = match
        result.items.append((index, obs, outcome))
    db.flush()
    return result


def ingest(db: Session, batch: ObservationBatch, user: User, ip: str | None) -> IngestResult:
    scope = load_active_scope(db, batch.scope_id, user.org_id)
    ensure_in_scope(scope, [item.target for item in batch.observations])
    stored = store_observations(db, user, batch.observations, scope.id)

    matches = matches_out(db, [obs.id for _, obs, _ in stored.items])
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="observation.ingest",
        entity_type="scope",
        entity_id=scope.id,
        payload={
            "created": stored.created,
            "updated": stored.updated,
            "sources": sorted({i.source_tool for i in batch.observations}),
        },
        ip=ip,
    )
    return IngestResult(
        created=stored.created,
        updated=stored.updated,
        items=[
            IngestItem(
                index=index,
                id=obs.id,
                outcome=outcome,  # type: ignore[arg-type]
                dedup_key=obs.dedup_key,
                matches=matches.get(obs.id, []),
            )
            for index, obs, outcome in stored.items
        ],
    )
