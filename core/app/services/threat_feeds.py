"""Chargement des catalogues de référence (NVD 2.0, KEV, EPSS) depuis des fichiers locaux.

Chaque chargement est tracé (source, version, date, empreinte) dans `reference_imports` et
idempotent : un fichier identique n'est pas rechargé. Les catalogues sont communs à toutes les
organisations : le chargement se fait en ligne de commande (administration), jamais par l'API.
"""

import csv
import io
import json
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CveRecord, EpssScore, KevEntry
from app.services.reference import record_import

CPE_RE_PARTS = 6


class FeedError(ValueError):
    """Fichier de catalogue illisible ou au mauvais format."""


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _cpe_entries(cve: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for conf in cve.get("configurations") or []:
        for node in conf.get("nodes") or []:
            for match in node.get("cpeMatch") or []:
                if not match.get("vulnerable", True):
                    continue
                parts = str(match.get("criteria", "")).split(":")
                if len(parts) < CPE_RE_PARTS or parts[1] != "2.3":
                    continue
                entry: dict[str, Any] = {"vendor": parts[3], "product": parts[4]}
                for src, dst in (
                    ("versionStartIncluding", "start_incl"),
                    ("versionStartExcluding", "start_excl"),
                    ("versionEndIncluding", "end_incl"),
                    ("versionEndExcluding", "end_excl"),
                ):
                    if match.get(src):
                        entry[dst] = match[src]
                if parts[5] not in ("*", "-") and not any(
                    k in entry for k in ("start_incl", "start_excl", "end_incl", "end_excl")
                ):
                    entry["exact"] = parts[5]
                out.append(entry)
    return out


def _cvss(cve: dict[str, Any]) -> float | None:
    metrics = cve.get("metrics") or {}
    for key in ("cvssMetricV31", "cvssMetricV40", "cvssMetricV30", "cvssMetricV2"):
        for item in metrics.get(key) or []:
            score = (item.get("cvssData") or {}).get("baseScore")
            if score is not None:
                return float(score)
    return None


def load_nvd(db: Session, content: bytes, version: str, source_url: str | None = None) -> int:
    try:
        doc = json.loads(content)
        items = doc["vulnerabilities"]
    except (ValueError, KeyError, TypeError) as exc:
        raise FeedError("Fichier NVD invalide (clé « vulnerabilities » attendue)") from exc
    ref, created = record_import(
        db, kind="nvd", source="NIST NVD 2.0", content=content, record_count=len(items),
        version=version, source_url=source_url,
    )  # fmt: skip
    if not created:
        return 0
    existing = {r.cve_id: r for r in db.scalars(select(CveRecord))}
    count = 0
    for item in items:
        cve = item.get("cve") or {}
        cve_id = cve.get("id")
        if not cve_id:
            continue
        desc = next(
            (d["value"] for d in cve.get("descriptions", []) if d.get("lang") == "en"), None
        )
        row = existing.get(cve_id) or CveRecord(cve_id=cve_id)
        row.description = desc
        row.cvss_score = _cvss(cve)
        row.published = _date(cve.get("published"))
        row.affected = _cpe_entries(cve)
        row.reference_import_id = ref.id
        db.add(row)
        count += 1
    db.flush()
    return count


def load_kev(db: Session, content: bytes, version: str, source_url: str | None = None) -> int:
    try:
        items = json.loads(content)["vulnerabilities"]
    except (ValueError, KeyError, TypeError) as exc:
        raise FeedError("Fichier KEV invalide (clé « vulnerabilities » attendue)") from exc
    ref, created = record_import(
        db, kind="kev", source="CISA KEV", content=content, record_count=len(items),
        version=version, source_url=source_url,
    )  # fmt: skip
    if not created:
        return 0
    existing = {r.cve_id: r for r in db.scalars(select(KevEntry))}
    count = 0
    for item in items:
        cve_id = item.get("cveID")
        if not cve_id:
            continue
        row = existing.get(cve_id) or KevEntry(cve_id=cve_id)
        row.date_added = _date(item.get("dateAdded"))
        row.due_date = _date(item.get("dueDate"))
        row.ransomware_use = str(item.get("knownRansomwareCampaignUse", "")).lower() == "known"
        row.reference_import_id = ref.id
        db.add(row)
        count += 1
    db.flush()
    return count


def load_epss(db: Session, content: bytes, version: str, source_url: str | None = None) -> int:
    lines = [ln for ln in content.decode("utf-8", errors="replace").splitlines() if ln.strip()]
    scored_on = None
    if lines and lines[0].startswith("#"):
        for token in lines[0].split(","):
            if token.strip().startswith("score_date"):
                scored_on = _date(token.split(":", 1)[1].strip())
        lines = lines[1:]
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    if not reader.fieldnames or not {"cve", "epss"} <= set(reader.fieldnames):
        raise FeedError("Fichier EPSS invalide (colonnes cve, epss attendues)")
    rows = list(reader)
    ref, created = record_import(
        db, kind="epss", source="FIRST EPSS", content=content, record_count=len(rows),
        version=version, source_url=source_url,
    )  # fmt: skip
    if not created:
        return 0
    existing = {r.cve_id: r for r in db.scalars(select(EpssScore))}
    count = 0
    for row in rows:
        try:
            score = float(row["epss"])
            percentile = float(row["percentile"]) if row.get("percentile") else None
        except ValueError:
            continue
        rec = existing.get(row["cve"]) or EpssScore(cve_id=row["cve"], score=score)
        rec.score, rec.percentile, rec.scored_on = score, percentile, scored_on
        rec.reference_import_id = ref.id
        db.add(rec)
        count += 1
    db.flush()
    return count


LOADERS = {"nvd": load_nvd, "kev": load_kev, "epss": load_epss}
