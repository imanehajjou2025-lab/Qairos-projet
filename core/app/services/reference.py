"""Chargement tracé des référentiels globaux : un chargement = une ligne de preuve d'origine."""

import hashlib
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ReferenceImport, ReferenceImportStatus


def record_import(
    db: Session,
    *,
    kind: str,
    source: str,
    content: bytes,
    record_count: int,
    version: str | None = None,
    source_url: str | None = None,
    published_on: date | None = None,
    loaded_by: str = "system",
    notes: str | None = None,
) -> tuple[ReferenceImport, bool]:
    """Enregistre l'origine d'un chargement. Un contenu identique (même type, même empreinte)
    n'est pas enregistré deux fois : on renvoie l'existant et `False`."""
    sha = hashlib.sha256(content).hexdigest()
    existing = db.scalar(
        select(ReferenceImport).where(ReferenceImport.kind == kind, ReferenceImport.sha256 == sha)
    )
    if existing:
        return existing, False
    row = ReferenceImport(
        kind=kind,
        source=source,
        source_url=source_url,
        version=version or "non précisée",
        published_on=published_on,
        fetched_at=datetime.now(UTC),
        sha256=sha,
        record_count=record_count,
        status=ReferenceImportStatus.LOADED,
        loaded_by=loaded_by,
        notes=notes,
    )
    db.add(row)
    db.flush()
    return row, True
