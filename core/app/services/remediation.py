"""Q-CONTROL : workflow de remédiation à états, avec séparation des tâches technique."""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import bad_request, conflict, forbidden
from app.models import (
    Evidence,
    EvidenceLink,
    FindingStatus,
    Observation,
    Remediation,
    RemediationEvent,
    RemediationStatus,
    Role,
    SodScope,
    TechnicalFinding,
    User,
)
from app.services import events, rbac

S = RemediationStatus

# Action du workflow -> permission qu'elle exerce (pour les règles de séparation des tâches).
ACTION_PERMISSION = {
    "assign": "remediation.assign",
    "submit": "remediation.submit",
    "verify": "remediation.verify",
    "close": "remediation.close",
}


def _now() -> datetime:
    return datetime.now(UTC)


def log(db: Session, r: Remediation, action: str, actor: User | None, **payload: Any) -> None:
    db.add(
        RemediationEvent(
            org_id=r.org_id,
            remediation_id=r.id,
            action=action,
            actor_id=actor.id if actor else None,
            payload=payload,
        )
    )


def require_status(r: Remediation, *allowed: S) -> None:
    if r.status not in allowed:
        names = ", ".join(s.value for s in allowed)
        raise conflict(f"Action impossible depuis l'état « {r.status.value} » (attendu : {names})")


def enforce_entity_sod(db: Session, r: Remediation, actor: User, action: str) -> None:
    """Applique les règles `entity` de l'organisation : un même utilisateur ne peut pas cumuler
    deux actions interdites sur la MÊME remédiation (d'après son journal)."""
    permission = ACTION_PERMISSION[action]
    done_by_actor = set(
        db.scalars(
            select(RemediationEvent.action).where(
                RemediationEvent.remediation_id == r.id, RemediationEvent.actor_id == actor.id
            )
        )
    )
    done_permissions = {ACTION_PERMISSION[a] for a in done_by_actor if a in ACTION_PERMISSION}
    for rule in rbac.active_sod_rules(db, r.org_id, SodScope.ENTITY):
        other = (
            rule.action_a
            if rule.action_b == permission
            else (rule.action_b if rule.action_a == permission else None)
        )
        if other and other in done_permissions:
            raise forbidden_sod(rule.code)


def forbidden_sod(code: str):  # type: ignore[no-untyped-def]
    from fastapi import HTTPException, status

    return HTTPException(
        status.HTTP_403_FORBIDDEN, f"Séparation des tâches (règle « {code} ») : action refusée"
    )


def _check_user(db: Session, org_id: uuid.UUID, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None or user.org_id != org_id or not user.is_active:
        raise bad_request("Responsable inconnu ou inactif")
    if user.role == Role.AI_SERVICE:
        raise bad_request("Un compte de service ne peut pas être responsable d'une remédiation")
    return user


def assign(db: Session, r: Remediation, actor: User, owner_id: uuid.UUID, due: date) -> None:
    require_status(r, S.APPLICABLE, S.IN_TREATMENT)
    _check_user(db, r.org_id, owner_id)
    enforce_entity_sod(db, r, actor, "assign")
    r.owner_id, r.due_date, r.status = owner_id, due, S.IN_TREATMENT
    log(db, r, "assign", actor, owner_id=str(owner_id), due_date=due.isoformat())


def submit(
    db: Session, r: Remediation, actor: User, note: str, applied_at: datetime | None
) -> None:
    require_status(r, S.IN_TREATMENT)
    if r.owner_id != actor.id:
        raise forbidden()
    enforce_entity_sod(db, r, actor, "submit")
    r.status, r.submitted_at, r.applied_at = S.AWAITING_VALIDATION, _now(), applied_at or _now()
    r.decision_note = note
    log(db, r, "submit", actor, note=note)


def valid_evidence(db: Session, r: Remediation) -> list[Evidence]:
    ids = db.scalars(
        select(EvidenceLink.evidence_id).where(
            EvidenceLink.org_id == r.org_id,
            EvidenceLink.entity_type == "remediation",
            EvidenceLink.entity_id == r.id,
        )
    )
    now = _now()
    return [
        e
        for e in (db.get(Evidence, i) for i in ids)
        if e is not None and e.sha256 and (e.expires_at is None or e.expires_at > now)
    ]


def rescan_confirms(db: Session, r: Remediation) -> bool:
    """Un nouveau scan postérieur à la soumission a eu lieu sur la cible et ne revoit plus le
    problème."""
    finding = db.get(TechnicalFinding, r.finding_id) if r.finding_id else None
    if finding is None or r.submitted_at is None or not finding.target:
        return False
    if finding.last_seen > r.submitted_at:
        return False  # revu après la correction annoncée
    newer = db.scalar(
        select(Observation.id)
        .where(
            Observation.org_id == r.org_id,
            Observation.target == finding.target,
            Observation.ingested_at > r.submitted_at,
        )
        .limit(1)
    )
    return newer is not None


def verify(db: Session, r: Remediation, actor: User, method: str, note: str | None) -> None:
    require_status(r, S.AWAITING_VALIDATION)
    if actor.id == r.owner_id:
        raise forbidden_sod("verifier-not-owner")
    enforce_entity_sod(db, r, actor, "verify")
    if method == "evidence":
        evidence = valid_evidence(db, r)
        if not evidence:
            raise conflict(
                "« Vérifié » exige au moins une preuve valide rattachée à la remédiation"
            )
        if any(e.created_by == actor.id for e in evidence):
            raise forbidden_sod("verifier-not-evidence-depositor")
    elif method == "rescan":
        if not rescan_confirms(db, r):
            raise conflict("Aucun nouveau scan postérieur ne confirme la correction")
    else:
        raise bad_request("Méthode de vérification inconnue (evidence ou rescan)")
    r.status, r.verified_by, r.verified_at, r.verification_method = (
        S.VERIFIED,
        actor.id,
        _now(),
        method,
    )
    log(db, r, "verify", actor, method=method, note=note)


def reject(db: Session, r: Remediation, actor: User, note: str) -> None:
    require_status(r, S.AWAITING_VALIDATION)
    if actor.id == r.owner_id:
        raise forbidden_sod("verifier-not-owner")
    r.status = S.IN_TREATMENT
    log(db, r, "reject", actor, note=note)


def close(db: Session, r: Remediation, actor: User, note: str | None) -> None:
    require_status(r, S.VERIFIED)
    if actor.id == r.owner_id:
        raise forbidden_sod("closer-not-owner")
    enforce_entity_sod(db, r, actor, "close")
    r.status, r.closed_by, r.closed_at = S.CLOSED, actor.id, _now()
    if r.finding_id:
        finding = db.get(TechnicalFinding, r.finding_id)
        if finding is not None:
            finding.status = FindingStatus.REMEDIATED
    log(db, r, "close", actor, note=note)
    events.emit(db, r.org_id, "remediation.closed", "remediation", r.id)


def accept_risk(db: Session, r: Remediation, actor: User, justification: str, until: date) -> None:
    require_status(r, S.APPLICABLE, S.IN_TREATMENT, S.AWAITING_VALIDATION)
    if actor.id == r.owner_id:
        raise forbidden_sod("acceptor-not-owner")
    if until <= _now().date():
        raise bad_request("La date d'expiration de l'acceptation doit être dans le futur")
    r.status, r.accepted_by, r.accepted_until, r.decision_note = (
        S.RISK_ACCEPTED,
        actor.id,
        until,
        justification,
    )
    if r.finding_id:
        finding = db.get(TechnicalFinding, r.finding_id)
        if finding is not None:
            finding.status = FindingStatus.ACCEPTED
    log(db, r, "accept_risk", actor, until=until.isoformat(), justification=justification)


def mark_not_applicable(db: Session, r: Remediation, actor: User, justification: str) -> None:
    require_status(r, S.APPLICABLE)
    r.status, r.decision_note = S.NOT_APPLICABLE, justification
    log(db, r, "not_applicable", actor, justification=justification)


def reopen(db: Session, r: Remediation, actor: User, note: str) -> None:
    require_status(r, S.VERIFIED, S.CLOSED)
    r.status, r.verified_by, r.verified_at, r.closed_by, r.closed_at = (
        S.IN_TREATMENT,
        None,
        None,
        None,
        None,
    )
    r.reopen_count += 1
    if r.finding_id:
        finding = db.get(TechnicalFinding, r.finding_id)
        if finding is not None and finding.status == FindingStatus.REMEDIATED:
            finding.status = FindingStatus.OPEN
    log(db, r, "reopen", actor, note=note, reopen_count=r.reopen_count)


def expire_acceptances(db: Session, org_id: uuid.UUID) -> int:
    """Les acceptations de risque échues repassent « applicable » (jamais éternelles)."""
    today = _now().date()
    count = 0
    for r in db.scalars(
        select(Remediation).where(
            Remediation.org_id == org_id,
            Remediation.status == S.RISK_ACCEPTED,
            Remediation.accepted_until < today,
        )
    ):
        r.status = S.APPLICABLE
        if r.finding_id:
            finding = db.get(TechnicalFinding, r.finding_id)
            if finding is not None and finding.status == FindingStatus.ACCEPTED:
                finding.status = FindingStatus.OPEN
        log(db, r, "acceptance_expired", None, until=str(r.accepted_until))
        events.emit(db, org_id, "remediation.acceptance_expired", "remediation", r.id)
        count += 1
    db.flush()
    return count
