"""M1 — analyse des accès (anomalies, conflits de rôles) et revues d'accès."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select

from app.deps import DbSession, client_ip, get_in_org, require_permission
from app.engines.quantum.temporal_engine import effective_status
from app.models import (
    AccessFinding,
    AccessFindingKind,
    AccessFindingStatus,
    AccessReview,
    AccessReviewItem,
    AccessReviewStatus,
    Severity,
    User,
)
from app.schemas.rbac import (
    AccessFindingDecision,
    AccessFindingOut,
    AccessReviewCreate,
    AccessReviewDetailOut,
    AccessReviewItemOut,
    AccessReviewOut,
    AnalysisRunOut,
    ReviewItemDecision,
)
from app.services import access, audit, events

analysis_router = APIRouter(prefix="/access-analysis", tags=["gouvernance des accès"])
reviews_router = APIRouter(prefix="/access-reviews", tags=["gouvernance des accès"])

Reader = Depends(require_permission("access.read"))
Reviewer = Depends(require_permission("access.review"))


@analysis_router.post("/run", response_model=AnalysisRunOut)
def run_analysis(request: Request, db: DbSession, user: User = Reviewer) -> AnalysisRunOut:
    counts = access.run_analysis(db, user.org_id)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="access.analysis_run",
        payload=counts,
        ip=client_ip(request),
    )
    events.emit(db, user.org_id, "access.analysis_completed", payload=counts)
    db.commit()
    return AnalysisRunOut(**counts)


@analysis_router.get("", response_model=list[AccessFindingOut])
def list_findings(
    db: DbSession,
    user: User = Reader,
    kind: AccessFindingKind | None = None,
    status_: AccessFindingStatus | None = Query(default=None, alias="status"),
    severity: Severity | None = None,
    user_id: uuid.UUID | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[AccessFinding]:
    stmt = select(AccessFinding).where(AccessFinding.org_id == user.org_id)
    if kind:
        stmt = stmt.where(AccessFinding.kind == kind)
    if status_:
        stmt = stmt.where(AccessFinding.status == status_)
    if severity:
        stmt = stmt.where(AccessFinding.severity == severity)
    if user_id:
        stmt = stmt.where(AccessFinding.user_id == user_id)
    stmt = stmt.order_by(AccessFinding.last_detected_at.desc(), AccessFinding.id)
    return list(db.scalars(stmt.limit(limit).offset(offset)))


@analysis_router.patch("/{finding_id}", response_model=AccessFindingOut)
def decide_finding(
    finding_id: uuid.UUID,
    body: AccessFindingDecision,
    request: Request,
    db: DbSession,
    user: User = Reviewer,
) -> AccessFinding:
    finding = get_in_org(db, AccessFinding, finding_id, user.org_id)
    finding.status = body.status
    finding.decided_by = user.id
    finding.decision_note = body.note
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="access.finding_decided",
        entity_type="access_finding",
        entity_id=finding.id,
        payload={"status": body.status.value},
        ip=client_ip(request),
    )
    db.commit()
    return finding


# --- Revues -------------------------------------------------------------------------


def _review_out(db: DbSession, review: AccessReview) -> AccessReviewOut:
    out = AccessReviewOut.model_validate(review)
    for key, value in access.review_counts(db, review.id).items():
        setattr(out, key, value)
    out.effective_status = effective_status(review.due_date, review.status.value)
    return out


@reviews_router.post("", response_model=AccessReviewOut, status_code=status.HTTP_201_CREATED)
def create_review(
    body: AccessReviewCreate, request: Request, db: DbSession, user: User = Reviewer
) -> AccessReviewOut:
    review = access.create_review(db, user.org_id, user, body.name, body.due_date, body.roles)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="access_review.create",
        entity_type="access_review",
        entity_id=review.id,
        payload={"name": review.name},
        ip=client_ip(request),
    )
    db.commit()
    return _review_out(db, review)


@reviews_router.get("", response_model=list[AccessReviewOut])
def list_reviews(
    db: DbSession,
    user: User = Reader,
    status_: AccessReviewStatus | None = Query(None, alias="status"),
) -> list[AccessReviewOut]:
    stmt = select(AccessReview).where(AccessReview.org_id == user.org_id)
    if status_:
        stmt = stmt.where(AccessReview.status == status_)
    return [_review_out(db, r) for r in db.scalars(stmt.order_by(AccessReview.created_at.desc()))]


@reviews_router.get("/{review_id}", response_model=AccessReviewDetailOut)
def get_review(review_id: uuid.UUID, db: DbSession, user: User = Reader) -> AccessReviewDetailOut:
    review = get_in_org(db, AccessReview, review_id, user.org_id)
    items = list(
        db.scalars(
            select(AccessReviewItem)
            .where(AccessReviewItem.review_id == review.id)
            .order_by(AccessReviewItem.created_at, AccessReviewItem.id)
        )
    )
    base = _review_out(db, review)
    return AccessReviewDetailOut(
        **base.model_dump(), items=[AccessReviewItemOut.model_validate(i) for i in items]
    )


def _item(db: DbSession, review: AccessReview, item_id: uuid.UUID) -> AccessReviewItem:
    item = get_in_org(db, AccessReviewItem, item_id, review.org_id)
    if item.review_id != review.id:
        from app.errors import not_found

        raise not_found()
    return item


@reviews_router.patch("/{review_id}/items/{item_id}", response_model=AccessReviewItemOut)
def decide_item(
    review_id: uuid.UUID,
    item_id: uuid.UUID,
    body: ReviewItemDecision,
    request: Request,
    db: DbSession,
    user: User = Reviewer,
) -> AccessReviewItem:
    review = get_in_org(db, AccessReview, review_id, user.org_id)
    item = _item(db, review, item_id)
    access.decide_item(db, review, item, user, body.decision, body.comment)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="access_review.decision",
        entity_type="access_review_item",
        entity_id=item.id,
        payload={"decision": body.decision.value, "target_user": str(item.user_id)},
        ip=client_ip(request),
    )
    db.commit()
    return item


@reviews_router.post("/{review_id}/items/{item_id}/apply", response_model=AccessReviewItemOut)
def apply_item(
    review_id: uuid.UUID, item_id: uuid.UUID, request: Request, db: DbSession, user: User = Reviewer
) -> AccessReviewItem:
    """Constate que la modification d'accès décidée a bien été faite (vérifié sur les droits)."""
    review = get_in_org(db, AccessReview, review_id, user.org_id)
    item = _item(db, review, item_id)
    access.apply_item(db, review, item, user)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="access_review.applied",
        entity_type="access_review_item",
        entity_id=item.id,
        payload={"target_user": str(item.user_id)},
        ip=client_ip(request),
    )
    db.commit()
    return item


@reviews_router.post("/{review_id}/complete", response_model=AccessReviewOut)
def complete_review(
    review_id: uuid.UUID, request: Request, db: DbSession, user: User = Reviewer
) -> AccessReviewOut:
    review = get_in_org(db, AccessReview, review_id, user.org_id)
    access.complete_review(db, review)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="access_review.complete",
        entity_type="access_review",
        entity_id=review.id,
        ip=client_ip(request),
    )
    db.commit()
    return _review_out(db, review)
