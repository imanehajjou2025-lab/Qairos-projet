"""Gouvernance des accès : analyse des privilèges / conflits / comptes inactifs et revues d'accès.

Tout est déterministe et explicable (règles et seuils ci-dessous). Les résultats sont des
**suggestions** : aucun droit n'est modifié automatiquement.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import bad_request, conflict, forbidden
from app.models import (
    AccessFinding,
    AccessFindingKind,
    AccessFindingStatus,
    AccessReview,
    AccessReviewItem,
    AccessReviewStatus,
    Confidence,
    ReviewDecision,
    Role,
    Severity,
    SodScope,
    User,
)
from app.services import rbac
from app.services.sessions import now

INACTIVE_DAYS = 90
NEVER_LOGGED_GRACE_DAYS = 30
REVIEW_MAX_AGE_DAYS = 180
MAX_ADMINS = 3
CUMUL_THRESHOLD = 3
ADMIN_PERMISSIONS = frozenset({"users.manage", "roles.manage"})


@dataclass
class Detected:
    fingerprint: str
    kind: AccessFindingKind
    user_id: uuid.UUID | None
    severity: Severity
    confidence: Confidence
    justification: str
    recommended_action: str
    details: dict[str, Any] = field(default_factory=dict)


def detect(db: Session, org_id: uuid.UUID, at: datetime) -> list[Detected]:
    users = list(
        db.scalars(
            select(User).where(User.org_id == org_id, User.is_active.is_(True)).order_by(User.email)
        )
    )
    rules = rbac.active_sod_rules(db, org_id, SodScope.STATIC)
    perms = {u.id: rbac.effective_permissions(db, u) for u in users}
    last_review: dict[uuid.UUID, datetime] = {
        uid: ts
        for uid, ts in db.execute(
            select(AccessReviewItem.user_id, func.max(AccessReviewItem.decided_at))
            .where(AccessReviewItem.org_id == org_id, AccessReviewItem.decided_at.is_not(None))
            .group_by(AccessReviewItem.user_id)
        )
    }
    found: list[Detected] = []
    humans = [u for u in users if u.role != Role.AI_SERVICE]

    for u in humans:
        is_admin = bool(perms[u.id] & ADMIN_PERMISSIONS)
        grace = u.created_at <= at - timedelta(days=NEVER_LOGGED_GRACE_DAYS)
        if u.last_login_at is None and grace:
            found.append(
                Detected(
                    f"inactive_account:never:{u.id}",
                    AccessFindingKind.INACTIVE_ACCOUNT,
                    u.id,
                    Severity.MEDIUM if is_admin else Severity.LOW,
                    Confidence.MEDIUM,
                    f"{u.email} n'a aucune connexion enregistrée depuis sa création "
                    f"(il y a plus de {NEVER_LOGGED_GRACE_DAYS} jours).",
                    "Vérifier que le compte est nécessaire, sinon le suspendre.",
                    {"last_login_at": None, "created_at": u.created_at.isoformat()},
                )
            )
        elif u.last_login_at is not None and u.last_login_at <= at - timedelta(days=INACTIVE_DAYS):
            found.append(
                Detected(
                    f"inactive_account:idle:{u.id}",
                    AccessFindingKind.INACTIVE_ACCOUNT,
                    u.id,
                    Severity.MEDIUM if is_admin else Severity.LOW,
                    Confidence.HIGH,
                    f"{u.email} ne s'est pas connecté depuis plus de {INACTIVE_DAYS} jours.",
                    "Suspendre le compte ou confirmer son besoin lors d'une revue d'accès.",
                    {"last_login_at": u.last_login_at.isoformat()},
                )
            )

        extra = perms[u.id] - rbac.primary_role_permissions(db, u)
        if len(extra) >= CUMUL_THRESHOLD:
            found.append(
                Detected(
                    f"excessive_privilege:cumul:{u.id}",
                    AccessFindingKind.EXCESSIVE_PRIVILEGE,
                    u.id,
                    Severity.MEDIUM,
                    Confidence.MEDIUM,
                    f"Les rôles additionnels de {u.email} ajoutent {len(extra)} permissions "
                    "à celles de son rôle principal (heuristique de cumul de privilèges).",
                    "Vérifier que ce cumul correspond à une responsabilité réelle.",
                    {"extra_permissions": sorted(extra)},
                )
            )

        if u.id not in last_review and grace:
            found.append(
                Detected(
                    f"review_overdue:never:{u.id}",
                    AccessFindingKind.REVIEW_OVERDUE,
                    u.id,
                    Severity.LOW,
                    Confidence.HIGH,
                    f"Les accès de {u.email} n'ont jamais fait l'objet d'une revue.",
                    "Inclure ce compte dans la prochaine revue d'accès.",
                    {},
                )
            )
        elif u.id in last_review and last_review[u.id] <= at - timedelta(days=REVIEW_MAX_AGE_DAYS):
            found.append(
                Detected(
                    f"review_overdue:old:{u.id}",
                    AccessFindingKind.REVIEW_OVERDUE,
                    u.id,
                    Severity.LOW,
                    Confidence.HIGH,
                    f"La dernière revue des accès de {u.email} date de plus de "
                    f"{REVIEW_MAX_AGE_DAYS} jours.",
                    "Inclure ce compte dans la prochaine revue d'accès.",
                    {"last_reviewed_at": last_review[u.id].isoformat()},
                )
            )

    admins = [u for u in humans if perms[u.id] & ADMIN_PERMISSIONS]
    if len(admins) > MAX_ADMINS:
        found.append(
            Detected(
                "excessive_privilege:admin-count",
                AccessFindingKind.EXCESSIVE_PRIVILEGE,
                None,
                Severity.MEDIUM,
                Confidence.MEDIUM,
                f"{len(admins)} comptes peuvent gérer les utilisateurs ou les rôles "
                f"(seuil indicatif : {MAX_ADMINS}).",
                "Réduire le nombre de comptes d'administration au strict nécessaire.",
                {"count": len(admins), "users": [u.email for u in admins]},
            )
        )

    for u in users:
        for rule in rbac.static_conflicts(perms[u.id], rules):
            found.append(
                Detected(
                    f"sod_conflict:{rule.code}:{u.id}",
                    AccessFindingKind.SOD_CONFLICT,
                    u.id,
                    rule.severity,
                    Confidence.HIGH,
                    f"{u.email} cumule « {rule.action_a} » et « {rule.action_b} » : "
                    f"{rule.description}",
                    "Retirer l'une des deux permissions (rôle principal ou rôle additionnel).",
                    {"rule": rule.code, "actions": [rule.action_a, rule.action_b]},
                )
            )
    return found


def run_analysis(db: Session, org_id: uuid.UUID) -> dict[str, int]:
    """Met à jour les anomalies : nouvelles, rouvertes, mises à jour, résolues automatiquement.
    Une anomalie écartée par un humain (« dismissed ») n'est jamais rouverte par le calcul."""
    at = now()
    detected = {d.fingerprint: d for d in detect(db, org_id, at)}
    existing = {
        f.fingerprint: f
        for f in db.scalars(select(AccessFinding).where(AccessFinding.org_id == org_id))
    }
    counts = {"detected": len(detected), "created": 0, "updated": 0, "reopened": 0, "resolved": 0}

    for fp, d in detected.items():
        row = existing.get(fp)
        if row is None:
            db.add(
                AccessFinding(
                    org_id=org_id,
                    kind=d.kind,
                    fingerprint=fp,
                    user_id=d.user_id,
                    severity=d.severity,
                    confidence=d.confidence,
                    justification=d.justification,
                    recommended_action=d.recommended_action,
                    details=d.details,
                    first_detected_at=at,
                    last_detected_at=at,
                )
            )
            counts["created"] += 1
            continue
        row.last_detected_at = at
        row.severity, row.confidence = d.severity, d.confidence
        row.justification, row.recommended_action, row.details = (
            d.justification,
            d.recommended_action,
            d.details,
        )
        if row.status == AccessFindingStatus.RESOLVED:
            row.status = AccessFindingStatus.OPEN
            row.resolved_at = None
            counts["reopened"] += 1
        else:
            counts["updated"] += 1

    for fp, row in existing.items():
        if fp not in detected and row.status in (
            AccessFindingStatus.OPEN,
            AccessFindingStatus.ACKNOWLEDGED,
        ):
            row.status = AccessFindingStatus.RESOLVED
            row.resolved_at = at
            counts["resolved"] += 1
    db.flush()
    return counts


# --- Revues d'accès ---------------------------------------------------------------


def _snapshot(db: Session, user: User) -> dict[str, Any]:
    open_kinds = sorted(
        {
            k.value
            for k in db.scalars(
                select(AccessFinding.kind).where(
                    AccessFinding.user_id == user.id,
                    AccessFinding.status.in_(
                        (AccessFindingStatus.OPEN, AccessFindingStatus.ACKNOWLEDGED)
                    ),
                )
            )
        }
    )
    return {
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.value,
        "additional_roles": [r.code for r in rbac.additional_roles(db, user.id, user.org_id)],
        "permissions": sorted(rbac.effective_permissions(db, user)),
        "is_active": user.is_active,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "open_findings": open_kinds,
    }


def create_review(
    db: Session,
    org_id: uuid.UUID,
    creator: User,
    name: str,
    due_date: Any,
    roles: list[str] | None,
) -> AccessReview:
    stmt = select(User).where(User.org_id == org_id, User.is_active.is_(True)).order_by(User.email)
    if roles:
        stmt = stmt.where(User.role.in_([Role(r) for r in roles]))
    users = list(db.scalars(stmt))
    if not users:
        raise bad_request("Aucun utilisateur actif ne correspond à cette revue")
    review = AccessReview(org_id=org_id, name=name, due_date=due_date, created_by=creator.id)
    db.add(review)
    db.flush()
    for u in users:
        db.add(
            AccessReviewItem(
                org_id=org_id, review_id=review.id, user_id=u.id, snapshot=_snapshot(db, u)
            )
        )
    db.flush()
    return review


def review_counts(db: Session, review_id: uuid.UUID) -> dict[str, int]:
    rows = db.execute(
        select(AccessReviewItem.decision, AccessReviewItem.applied_at.is_(None), func.count())
        .where(AccessReviewItem.review_id == review_id)
        .group_by(AccessReviewItem.decision, AccessReviewItem.applied_at.is_(None))
    ).all()
    total = sum(n for _, _, n in rows)
    pending = sum(n for d, _, n in rows if d == ReviewDecision.PENDING)
    to_apply = sum(
        n
        for d, not_applied, n in rows
        if d in (ReviewDecision.REVOKE, ReviewDecision.MODIFY) and not_applied
    )
    return {"items_total": total, "items_pending": pending, "items_to_apply": to_apply}


def decide_item(
    db: Session,
    review: AccessReview,
    item: AccessReviewItem,
    reviewer: User,
    decision: ReviewDecision,
    comment: str | None,
) -> None:
    if review.status != AccessReviewStatus.OPEN:
        raise conflict("Cette revue n'est plus ouverte")
    if item.user_id == reviewer.id:
        # Séparation des tâches : on ne révise pas ses propres accès.
        raise forbidden()
    if decision in (ReviewDecision.REVOKE, ReviewDecision.MODIFY) and not (comment or "").strip():
        raise bad_request("Un commentaire est obligatoire pour retirer ou modifier des accès")
    item.decision = decision
    item.comment = comment
    item.reviewer_id = reviewer.id
    item.decided_at = now()
    item.applied_at = item.applied_by = None


def verify_applied(db: Session, item: AccessReviewItem) -> bool:
    """Le changement recommandé a-t-il eu lieu depuis la revue ? (comparaison avec l'instantané)"""
    user = db.get(User, item.user_id)
    if user is None:
        return True
    if not user.is_active and item.snapshot.get("is_active", True):
        return True
    current = _snapshot(db, user)
    return any(
        current[k] != item.snapshot.get(k) for k in ("role", "additional_roles", "permissions")
    )


def apply_item(db: Session, review: AccessReview, item: AccessReviewItem, by: User) -> None:
    if item.decision not in (ReviewDecision.REVOKE, ReviewDecision.MODIFY):
        raise conflict("Cette décision ne demande aucune modification d'accès")
    if not verify_applied(db, item):
        raise conflict("Aucune modification des accès n'est constatée depuis la revue")
    item.applied_by = by.id
    item.applied_at = now()


def complete_review(db: Session, review: AccessReview) -> None:
    if review.status != AccessReviewStatus.OPEN:
        raise conflict("Cette revue n'est plus ouverte")
    if review_counts(db, review.id)["items_pending"]:
        raise conflict("Toutes les lignes doivent être décidées avant de clôturer la revue")
    review.status = AccessReviewStatus.COMPLETED
    review.completed_at = now()
