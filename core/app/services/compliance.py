"""M10 : chargement tracé des référentiels et synthèse de conformité."""

import json
import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ControlAssessment,
    ControlMapping,
    Framework,
    Requirement,
    RequirementApplicability,
    RequirementType,
)
from app.services.reference import record_import
from app.services.threat_feeds import FeedError

# Statut d'une exigence = le plus défavorable de ses contrôles (lecture prudente).
_RANK = {"non_compliant": 0, "partial": 1, "not_assessed": 2, "compliant": 3}


def load_framework(db: Session, content: bytes) -> tuple[Framework, int]:
    """Charge un référentiel JSON : {code, name, version, source, requirements:[{ref, title…}]}.
    Les exigences gardent leur type et `source_verified` (validation humaine des textes)."""
    try:
        doc = json.loads(content)
        code, name, version, source = doc["code"], doc["name"], doc["version"], doc["source"]
        items = doc["requirements"]
        if not isinstance(items, list) or not items:
            raise ValueError("aucune exigence")
    except (ValueError, KeyError, TypeError) as exc:
        raise FeedError("Référentiel invalide (code, name, version, source, requirements)") from exc
    refs = [i.get("ref") for i in items]
    if not all(refs) or len(set(refs)) != len(refs):
        raise FeedError("Références d'exigences manquantes ou en double")
    try:
        types = [RequirementType(i.get("type", "normative")) for i in items]
    except ValueError as exc:
        raise FeedError(f"Type d'exigence inconnu : {exc}") from exc
    ref_row, _ = record_import(
        db,
        kind=f"framework:{code}",
        source=source,
        content=content,
        record_count=len(items),
        version=version,
        source_url=doc.get("source_url"),
    )
    fw = db.scalar(select(Framework).where(Framework.code == code, Framework.version == version))
    if fw is None:
        fw = Framework(code=code, version=version, name=name, source=source)
        db.add(fw)
    fw.name, fw.source, fw.source_url = name, source, doc.get("source_url")
    fw.license_note = doc.get("license_note")
    fw.published_on = date.fromisoformat(doc["published_on"]) if doc.get("published_on") else None
    fw.reference_import_id = ref_row.id
    db.flush()
    existing = {
        r.ref: r for r in db.scalars(select(Requirement).where(Requirement.framework_id == fw.id))
    }
    for item, rtype in zip(items, types, strict=True):
        row = existing.get(item["ref"]) or Requirement(
            framework_id=fw.id, ref=item["ref"], title=""
        )
        row.title = str(item.get("title", item["ref"]))[:300]
        row.short_text = item.get("short_text")
        row.type = rtype
        row.source_verified = bool(item.get("source_verified", False))
        db.add(row)
    db.flush()
    return fw, len(items)


def summary(
    db: Session, org_id: uuid.UUID, framework_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    frameworks = list(db.scalars(select(Framework).order_by(Framework.code)))
    if framework_id:
        frameworks = [f for f in frameworks if f.id == framework_id]
    not_applicable = set(
        db.scalars(
            select(RequirementApplicability.requirement_id).where(
                RequirementApplicability.org_id == org_id,
                RequirementApplicability.applicable.is_(False),
            )
        )
    )
    assessments = {
        a.control_id: a.status.value
        for a in db.scalars(select(ControlAssessment).where(ControlAssessment.org_id == org_id))
    }
    controls_of: dict[uuid.UUID, list[uuid.UUID]] = {}
    for m in db.scalars(select(ControlMapping).where(ControlMapping.org_id == org_id)):
        controls_of.setdefault(m.requirement_id, []).append(m.control_id)
    out = []
    for fw in frameworks:
        counts = {
            "compliant": 0,
            "partial": 0,
            "non_compliant": 0,
            "not_assessed": 0,
            "not_covered": 0,
        }
        total = excluded = unverified = 0
        for req in db.scalars(select(Requirement).where(Requirement.framework_id == fw.id)):
            total += 1
            unverified += 0 if req.source_verified else 1
            if req.id in not_applicable:
                excluded += 1
                continue
            statuses = [assessments.get(c, "not_assessed") for c in controls_of.get(req.id, [])]
            if not statuses:
                counts["not_covered"] += 1
            else:
                counts[min(statuses, key=_RANK.__getitem__)] += 1
        applicable = total - excluded
        out.append(
            {
                "framework_id": fw.id,
                "code": fw.code,
                "name": fw.name,
                "version": fw.version,
                "requirements_total": total,
                "not_applicable": excluded,
                "applicable": applicable,
                "unverified_sources": unverified,
                "counts": counts,
                "compliance_rate": round(counts["compliant"] / applicable, 3)
                if applicable
                else None,
                "coverage_rate": round((applicable - counts["not_covered"]) / applicable, 3)
                if applicable
                else None,
            }
        )
    return out


def gaps(db: Session, org_id: uuid.UUID, framework_id: uuid.UUID) -> list[dict[str, Any]]:
    """Exigences applicables non conformes, partielles, non évaluées ou sans contrôle."""
    not_applicable = set(
        db.scalars(
            select(RequirementApplicability.requirement_id).where(
                RequirementApplicability.org_id == org_id,
                RequirementApplicability.applicable.is_(False),
            )
        )
    )
    assessments = {
        a.control_id: a.status.value
        for a in db.scalars(select(ControlAssessment).where(ControlAssessment.org_id == org_id))
    }
    controls_of: dict[uuid.UUID, list[uuid.UUID]] = {}
    for m in db.scalars(select(ControlMapping).where(ControlMapping.org_id == org_id)):
        controls_of.setdefault(m.requirement_id, []).append(m.control_id)
    out = []
    for req in db.scalars(
        select(Requirement)
        .where(Requirement.framework_id == framework_id)
        .order_by(Requirement.ref)
    ):
        if req.id in not_applicable:
            continue
        statuses = [assessments.get(c, "not_assessed") for c in controls_of.get(req.id, [])]
        state = "not_covered" if not statuses else min(statuses, key=_RANK.__getitem__)
        if state != "compliant":
            out.append(
                {
                    "requirement_id": req.id,
                    "ref": req.ref,
                    "title": req.title,
                    "type": req.type.value,
                    "state": state,
                    "controls": [str(c) for c in controls_of.get(req.id, [])],
                }
            )
    return out
