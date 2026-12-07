"""Traçabilité des référentiels globaux (sources, versions, dates) — lecture seule."""

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.deps import CurrentUser, DbSession
from app.models import ReferenceImport
from app.schemas.evidence import ReferenceImportOut

router = APIRouter(prefix="/reference-imports", tags=["référentiels"])


@router.get("", response_model=list[ReferenceImportOut])
def list_reference_imports(
    db: DbSession,
    _: CurrentUser,
    kind: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[ReferenceImport]:
    """Les référentiels (CVE, KEV, EPSS, cadres normatifs…) sont communs à toutes les
    organisations ; chaque chargement garde source, version, date et empreinte."""
    stmt = select(ReferenceImport).order_by(ReferenceImport.fetched_at.desc())
    if kind:
        stmt = stmt.where(ReferenceImport.kind == kind)
    return list(db.scalars(stmt.limit(limit)))
