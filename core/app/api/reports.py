# ruff: noqa: E501
"""Rapports (S7) : instantanés avant / après, changements, proposition de criticité, export PDF."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.deps import CurrentOrg, CurrentUser, DbSession, get_in_org
from app.errors import forbidden, unprocessable
from app.models import Asset, Organization, Snapshot
from app.services import audit, report_details
from app.services import dashboard as dash
from app.services import reports as svc
from app.services.report_render import render_html

router = APIRouter(tags=["Rapports"])
REPORT_ROLES = ("admin", "rssi", "executive", "auditor")


def _guard(user: Any) -> None:
    if user.role.value not in REPORT_ROLES:
        raise forbidden()


class SnapshotIn(BaseModel):
    label: str = Field(min_length=1, max_length=200)


def _view(s: Snapshot, full: bool = False) -> dict[str, Any]:
    out = {"id": s.id, "label": s.label, "created_at": s.created_at, "ledger_head": s.ledger_head,
           "taken_by": s.taken_by}  # fmt: skip
    return {**out, "metrics": s.metrics} if full else out


@router.post("/snapshots", status_code=201)
def create_snapshot(body: SnapshotIn, db: DbSession, user: CurrentUser) -> dict[str, Any]:
    _guard(user)
    snap = svc.capture(db, user, body.label)
    audit.record(db, org_id=user.org_id, user_id=user.id, action="snapshot.create",
                 entity_type="snapshot", entity_id=snap.id, payload={"label": body.label})  # fmt: skip
    db.commit()
    return _view(snap)


@router.get("/snapshots")
def list_snapshots(db: DbSession, org: CurrentOrg, user: CurrentUser) -> list[dict[str, Any]]:
    _guard(user)
    rows = db.scalars(
        select(Snapshot).where(Snapshot.org_id == org).order_by(Snapshot.created_at.desc())
    )
    return [_view(s) for s in rows]


@router.get("/snapshots/compare")
def compare_snapshots(
    db: DbSession, org: CurrentOrg, user: CurrentUser, before: uuid.UUID, after: uuid.UUID
) -> dict[str, Any]:
    _guard(user)
    return svc.compare(svc.get_snapshot(db, org, before), svc.get_snapshot(db, org, after))


@router.get("/snapshots/{snapshot_id}")
def get_snapshot(
    snapshot_id: uuid.UUID, db: DbSession, org: CurrentOrg, user: CurrentUser
) -> dict[str, Any]:
    _guard(user)
    return _view(svc.get_snapshot(db, org, snapshot_id), full=True)


@router.get("/changes")
def changes(db: DbSession, org: CurrentOrg, user: CurrentUser, since: datetime) -> dict[str, Any]:
    _guard(user)
    if since.tzinfo is None:
        raise unprocessable("`since` doit comporter un fuseau horaire (ex. 2026-12-01T00:00:00Z)")
    return svc.changes_since(db, org, since)


@router.get("/criticality/proposals")
def criticality_proposals(db: DbSession, org: CurrentOrg, user: CurrentUser,
                          only_differing: bool = Query(default=True)) -> list[dict[str, Any]]:  # fmt: skip
    if user.role.value not in ("admin", "rssi", "analyst"):
        raise forbidden()
    assets = db.scalars(
        select(Asset).where(Asset.org_id == org, Asset.archived.is_(False)).order_by(Asset.name)
    )
    out = [svc.criticality_proposal(db, org, a) for a in assets]
    return [p for p in out if p["proposed"] is not None and (p["differs"] or not only_differing)]


@router.get("/criticality/proposals/{asset_id}")
def criticality_proposal(
    asset_id: uuid.UUID, db: DbSession, org: CurrentOrg, user: CurrentUser
) -> dict[str, Any]:
    if user.role.value not in ("admin", "rssi", "analyst"):
        raise forbidden()
    return svc.criticality_proposal(db, org, get_in_org(db, Asset, asset_id, org))


@router.get("/reports/summary")
def summary_report(
    db: DbSession, org: CurrentOrg, user: CurrentUser,
    format: str = Query(default="html", pattern="^(html|pdf)$"),
    before: uuid.UUID | None = None, after: uuid.UUID | None = None,
) -> Response:  # fmt: skip
    """Rapport de synthèse HTML ou PDF, avec comparaison avant / après si deux instantanés sont donnés."""
    _guard(user)
    comparison = None
    if before and after:
        comparison = svc.compare(
            svc.get_snapshot(db, org, before), svc.get_snapshot(db, org, after)
        )
    elif before or after:
        raise unprocessable("Fournir `before` et `after` ensemble, ou aucun des deux")
    organization = db.get(Organization, org)
    document = render_html(
        "QAIROS — rapport de synthèse", dash.report(db, org), comparison,
        organization.name if organization else "", report_details.collect(db, user),
    )  # fmt: skip
    if format == "html":
        return Response(document, media_type="text/html; charset=utf-8")
    try:
        pdf = svc.html_to_pdf(document)
    except svc.PdfUnavailableError as exc:
        return Response(str(exc), status_code=503, media_type="text/plain; charset=utf-8")
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="qairos-rapport.pdf"'})  # fmt: skip
