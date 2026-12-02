import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query, Request
from sqlalchemy import case, exists, select
from sqlalchemy.orm import Session, aliased

from app.deps import Collector, CurrentOrg, DbSession, ObservationReviewer, client_ip, get_in_org
from app.errors import unprocessable
from app.models import (
    Asset,
    MatchType,
    Observation,
    ObservationMatch,
    ObservationSighting,
    ObservationStatus,
    ObservationType,
    Severity,
    Verification,
)
from app.schemas.collect import (
    IngestResult,
    MatchDecision,
    ObservationBatch,
    ObservationDetail,
    ObservationOut,
    ObservationUpdate,
    SightingOut,
)
from app.services import audit
from app.services.changes import apply_changes
from app.services.crypto.inventory import link_confirmed_observation
from app.services.ingestion import ingest, matches_out

router = APIRouter(prefix="/observations", tags=["collecte"])

SEVERITY_RANK = case({s: rank for rank, s in enumerate(Severity)}, value=Observation.severity)


def _outs(db: Session, observations: list[Observation]) -> list[ObservationOut]:
    matches = matches_out(db, [o.id for o in observations])
    return [
        ObservationOut.model_validate(o).model_copy(update={"matches": matches.get(o.id, [])})
        for o in observations
    ]


def _detail(db: Session, obs: Observation) -> ObservationDetail:
    sightings = db.scalars(
        select(ObservationSighting)
        .where(ObservationSighting.observation_id == obs.id)
        .order_by(ObservationSighting.observed_at, ObservationSighting.id)
    )
    base = _outs(db, [obs])[0]
    return ObservationDetail(
        **base.model_dump(), sightings=[SightingOut.model_validate(s) for s in sightings]
    )


def _has_match(match_type: MatchType):  # type: ignore[no-untyped-def]
    m = aliased(ObservationMatch)
    return exists().where(m.observation_id == Observation.id, m.match_type == match_type)


@router.post("", response_model=IngestResult)
def ingest_batch(
    body: ObservationBatch, request: Request, db: DbSession, user: Collector
) -> IngestResult:
    """Ingestion d'un lot (contrat contracts/observation.schema.json), tout-ou-rien."""
    result = ingest(db, body, user, client_ip(request))
    db.commit()
    return result


@router.get("", response_model=list[ObservationOut])
def list_observations(
    db: DbSession,
    org_id: CurrentOrg,
    type: ObservationType | None = None,
    severity: Severity | None = None,
    status: ObservationStatus | None = None,
    verification: Verification | None = None,
    source_tool: str | None = None,
    asset_id: uuid.UUID | None = Query(
        default=None, description="Rattachées (confirmées) à cet actif"
    ),
    unmatched: bool = Query(default=False, description="Sans aucun rattachement confirmé"),
    q: str | None = Query(default=None, max_length=100, description="Recherche sur la cible"),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> list[ObservationOut]:
    stmt = select(Observation).where(Observation.org_id == org_id)
    if type is not None:
        stmt = stmt.where(Observation.type == type)
    if severity is not None:
        stmt = stmt.where(Observation.severity == severity)
    if status is not None:
        stmt = stmt.where(Observation.status == status)
    if verification is not None:
        stmt = stmt.where(Observation.verification == verification)
    if source_tool:
        stmt = stmt.where(Observation.source_tool == source_tool)
    if asset_id is not None:
        m = aliased(ObservationMatch)
        stmt = stmt.where(
            exists().where(
                m.observation_id == Observation.id,
                m.asset_id == asset_id,
                m.match_type == MatchType.CONFIRMED,
            )
        )
    if unmatched:
        stmt = stmt.where(~_has_match(MatchType.CONFIRMED))
    if q:
        stmt = stmt.where(Observation.target.ilike(f"%{q.strip()}%"))
    stmt = stmt.order_by(Observation.last_seen.desc(), Observation.id).limit(limit).offset(offset)
    return _outs(db, list(db.scalars(stmt)))


@router.get("/uncertain", response_model=list[ObservationOut])
def uncertain_queue(db: DbSession, org_id: CurrentOrg) -> list[ObservationOut]:
    """File de l'analyste : rattachements incertains, sans actif confirmé."""
    stmt = (
        select(Observation)
        .where(
            Observation.org_id == org_id,
            _has_match(MatchType.UNCERTAIN),
            ~_has_match(MatchType.CONFIRMED),
        )
        .order_by(SEVERITY_RANK.desc(), Observation.last_seen.desc())
    )
    return _outs(db, list(db.scalars(stmt)))


@router.get("/{observation_id}", response_model=ObservationDetail)
def get_observation(
    observation_id: uuid.UUID, db: DbSession, org_id: CurrentOrg
) -> ObservationDetail:
    return _detail(db, get_in_org(db, Observation, observation_id, org_id))


@router.patch("/{observation_id}", response_model=ObservationDetail)
def update_observation(
    observation_id: uuid.UUID,
    body: ObservationUpdate,
    request: Request,
    db: DbSession,
    user: ObservationReviewer,
) -> ObservationDetail:
    obs = get_in_org(db, Observation, observation_id, user.org_id)
    diff = apply_changes(obs, body)
    if diff:
        audit.record(
            db,
            org_id=user.org_id,
            user_id=user.id,
            action="observation.update",
            entity_type="observation",
            entity_id=obs.id,
            payload=diff,
            ip=client_ip(request),
        )
        db.commit()
    return _detail(db, obs)


@router.post("/{observation_id}/match", response_model=ObservationDetail)
def decide_match(
    observation_id: uuid.UUID,
    body: MatchDecision,
    request: Request,
    db: DbSession,
    user: ObservationReviewer,
) -> ObservationDetail:
    """Décision de l'analyste : confirmer ou rejeter le rattachement à un actif."""
    obs = get_in_org(db, Observation, observation_id, user.org_id)
    asset = get_in_org(db, Asset, body.asset_id, user.org_id)
    if body.decision == "confirm" and asset.archived:
        raise unprocessable("Impossible de rattacher une observation à un actif archivé")
    match = db.scalar(
        select(ObservationMatch).where(
            ObservationMatch.observation_id == obs.id, ObservationMatch.asset_id == asset.id
        )
    )
    new_type = MatchType.CONFIRMED if body.decision == "confirm" else MatchType.REJECTED
    reason = body.reason or (
        "confirmé par l'analyste" if new_type == MatchType.CONFIRMED else "rejeté par l'analyste"
    )
    before = None if match is None else match.match_type.value
    if match is None:
        match = ObservationMatch(
            org_id=user.org_id,
            observation_id=obs.id,
            asset_id=asset.id,
            reason=reason,
            match_type=new_type,
        )
        db.add(match)
    else:
        match.match_type = new_type
        match.reason = reason
    match.decided_by = user.id
    match.decided_at = datetime.now(UTC)
    if new_type == MatchType.CONFIRMED:
        link_confirmed_observation(db, obs.id, asset.id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action=f"observation.match_{body.decision}",
        entity_type="observation",
        entity_id=obs.id,
        payload={"asset_id": str(asset.id), "asset": asset.name, "before": before},
        ip=client_ip(request),
    )
    db.commit()
    return _detail(db, obs)
