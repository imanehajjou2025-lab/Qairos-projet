# ruff: noqa: E501
"""Rapports (S7) : instantanés avant / après, changements, proposition de criticité, export PDF."""

import hashlib
import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deps import CurrentOrg, CurrentUser, DbSession, get_in_org
from app.errors import forbidden, unprocessable
from app.models import Asset, Organization, ReportArchive, Snapshot, User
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


def _render(
    db: Session, user: User, fmt: str, before: uuid.UUID | None, after: uuid.UUID | None
) -> tuple[bytes, str | None]:
    """Fabrique le document (HTML ou PDF) et le libellé de la comparaison éventuelle."""
    org = user.org_id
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
    title = (
        f"{comparison['before']['label']} → {comparison['after']['label']}" if comparison else None
    )
    return (document.encode("utf-8") if fmt == "html" else svc.html_to_pdf(document)), title


MEDIA = {"html": "text/html; charset=utf-8", "pdf": "application/pdf"}


def _file(content: bytes, fmt: str, filename: str) -> Response:
    headers = {"X-Content-Type-Options": "nosniff"}
    if fmt == "pdf":
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return Response(content, media_type=MEDIA[fmt], headers=headers)


def _unavailable(exc: Exception) -> Response:
    return Response(str(exc), status_code=503, media_type="text/plain; charset=utf-8")


@router.get("/reports/summary")
def summary_report(
    db: DbSession, org: CurrentOrg, user: CurrentUser,
    format: str = Query(default="html", pattern="^(html|pdf)$"),
    before: uuid.UUID | None = None, after: uuid.UUID | None = None,
) -> Response:  # fmt: skip
    """Aperçu du rapport de synthèse, sans l'enregistrer."""
    _guard(user)
    try:
        content, _ = _render(db, user, format, before, after)
    except svc.PdfUnavailableError as exc:
        return _unavailable(exc)
    return _file(content, format, "qairos-rapport.pdf")


class ReportIn(BaseModel):
    format: Literal["pdf", "html"] = "html"
    before: uuid.UUID | None = None
    after: uuid.UUID | None = None


def _report_view(r: ReportArchive, author: str | None) -> dict[str, Any]:
    return {"id": r.id, "format": r.format, "comparison": r.comparison, "size": r.size,
            "sha256": r.sha256, "created_at": r.created_at, "author": author}  # fmt: skip


@router.post("/reports", status_code=201, response_model=None)
def create_report(body: ReportIn, db: DbSession, user: CurrentUser) -> dict[str, Any] | Response:
    """Génère un rapport et le conserve avec sa date, son auteur et son empreinte SHA-256."""
    _guard(user)
    try:
        content, comparison = _render(db, user, body.format, body.before, body.after)
    except svc.PdfUnavailableError as exc:
        return _unavailable(exc)
    report = ReportArchive(
        org_id=user.org_id, format=body.format, comparison=comparison, size=len(content),
        sha256=hashlib.sha256(content).hexdigest(), content=content, generated_by=user.id,
    )  # fmt: skip
    db.add(report)
    db.flush()
    audit.record(db, org_id=user.org_id, user_id=user.id, action="report.create",
                 entity_type="report", entity_id=report.id,
                 payload={"format": body.format, "sha256": report.sha256})  # fmt: skip
    db.commit()
    return _report_view(report, user.full_name)


@router.get("/reports")
def list_reports(db: DbSession, org: CurrentOrg, user: CurrentUser) -> list[dict[str, Any]]:
    _guard(user)
    rows = db.execute(
        select(ReportArchive, User.full_name)
        .outerjoin(User, User.id == ReportArchive.generated_by)
        .where(ReportArchive.org_id == org)
        .order_by(ReportArchive.created_at.desc())
        .limit(200)
    )
    return [_report_view(report, author) for report, author in rows]


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: uuid.UUID, db: DbSession, org: CurrentOrg, user: CurrentUser
) -> Response:
    _guard(user)
    report = get_in_org(db, ReportArchive, report_id, org)
    name = f"qairos-rapport-{report.created_at:%Y%m%d-%H%M}.{report.format}"
    response = _file(report.content, report.format, name)
    response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
    return response
