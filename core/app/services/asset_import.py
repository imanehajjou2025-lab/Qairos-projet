"""Import CSV des actifs (tout-ou-rien, avec rapport ligne par ligne).

Colonnes reconnues (en-têtes anglais ou français, casse et accents ignorés) :
name/nom (obligatoire), type (obligatoire à la création), hostname/hote, ip, fqdn,
owner/proprietaire, location/localisation, criticality/criticite, dgssi_level/niveau_dgssi,
internet_exposed/expose_internet, zone (nom d'une zone existante),
services (noms de services existants séparés par « | »).
Un actif existant (même nom) est mis à jour ; seules les colonnes présentes sont modifiées.
"""

import csv
import io
import unicodedata
import uuid
from typing import Any

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import french_message
from app.models import Asset, BusinessService, ServiceAsset, User, Zone
from app.schemas.assets import AssetCreate, AssetUpdate, ImportReport, ImportRowError
from app.services import audit
from app.services.assets import create_asset, update_asset

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000

ALIASES = {
    "name": "name",
    "nom": "name",
    "type": "type",
    "hostname": "hostname",
    "hote": "hostname",
    "nom_hote": "hostname",
    "ip": "ip",
    "adresse_ip": "ip",
    "fqdn": "fqdn",
    "owner": "owner",
    "proprietaire": "owner",
    "location": "location",
    "localisation": "location",
    "criticality": "criticality",
    "criticite": "criticality",
    "dgssi_level": "dgssi_level",
    "niveau_dgssi": "dgssi_level",
    "dgssi": "dgssi_level",
    "internet_exposed": "internet_exposed",
    "expose_internet": "internet_exposed",
    "zone": "zone",
    "services": "services",
}
TRUE = {"true", "1", "oui", "yes", "vrai", "o", "y"}
FALSE = {"false", "0", "non", "no", "faux", "n"}
OPTIONAL_TEXT = {"hostname", "ip", "fqdn", "owner", "location"}


def import_failed(report: ImportReport) -> HTTPException:
    lines = len(report.errors)
    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={
            "message": f"Import refusé : {lines} ligne(s) invalide(s), rien n'a été enregistré",
            **report.model_dump(),
        },
    )


def _normalize_header(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.strip().lower())
    value = "".join(c for c in value if not unicodedata.combining(c))
    return value.replace(" ", "_").replace("-", "_")


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252")  # export Excel français


def _parse_bool(value: str) -> bool | str:
    low = value.lower()
    if low in TRUE:
        return True
    if low in FALSE:
        return False
    return value  # laissé tel quel : la validation produira l'erreur


def import_assets(
    db: Session, content: bytes, user: User, ip: str | None, *, dry_run: bool = False
) -> ImportReport:
    report = ImportReport(dry_run=dry_run)
    text = _decode(content)
    first_line = text.split("\n", 1)[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)

    try:
        raw_header = next(reader)
    except StopIteration:
        report.errors.append(ImportRowError(line=1, errors=["fichier vide"]))
        return report
    header = [ALIASES.get(_normalize_header(h)) for h in raw_header]
    unknown = [h for h, key in zip(raw_header, header, strict=True) if key is None and h.strip()]
    if "name" not in header:
        report.errors.append(
            ImportRowError(line=1, errors=["colonne « name » (ou « nom ») absente"])
        )
        return report
    if unknown:
        report.errors.append(
            ImportRowError(line=1, errors=[f"colonnes inconnues : {', '.join(unknown)}"])
        )
        return report

    org_id = user.org_id
    zones = {z.name.lower(): z.id for z in db.scalars(select(Zone).where(Zone.org_id == org_id))}
    services = {
        s.name.lower(): s.id
        for s in db.scalars(select(BusinessService).where(BusinessService.org_id == org_id))
    }
    existing = {a.name: a for a in db.scalars(select(Asset).where(Asset.org_id == org_id))}
    seen: set[str] = set()
    rows = 0

    for line_no, cells in enumerate(reader, start=2):
        if not any(c.strip() for c in cells):
            continue
        rows += 1
        if rows > MAX_ROWS:
            report.errors.append(
                ImportRowError(line=line_no, errors=[f"plus de {MAX_ROWS} lignes"])
            )
            break
        if len(cells) != len(header):
            report.errors.append(
                ImportRowError(
                    line=line_no,
                    errors=[f"{len(cells)} colonnes au lieu de {len(header)}"],
                )
            )
            continue

        row = {key: cell.strip() for key, cell in zip(header, cells, strict=True) if key}
        errors: list[str] = []
        name = row.get("name", "")
        if name in seen:
            errors.append(f"actif « {name} » présent plusieurs fois dans le fichier")
        seen.add(name)

        data: dict[str, Any] = {}
        for key, value in row.items():
            if key in ("zone", "services"):
                continue
            if value == "":
                if key in OPTIONAL_TEXT:
                    data[key] = None  # colonne présente mais vide : on efface
                continue
            data[key] = _parse_bool(value) if key == "internet_exposed" else value

        if "zone" in row:
            zone_name = row["zone"]
            if zone_name:
                zone_id = zones.get(zone_name.lower())
                if zone_id is None:
                    errors.append(f"zone : « {zone_name} » inconnue")
                data["zone_id"] = zone_id
            else:
                data["zone_id"] = None

        service_ids: list[uuid.UUID] = []
        for service_name in filter(None, (s.strip() for s in row.get("services", "").split("|"))):
            service_id = services.get(service_name.lower())
            if service_id is None:
                errors.append(f"services : « {service_name} » inconnu")
            else:
                service_ids.append(service_id)

        current = existing.get(name)
        try:
            body: AssetCreate | AssetUpdate = (
                AssetUpdate(**data) if current else AssetCreate(**data)
            )
        except ValidationError as exc:
            errors.extend(
                f"{'.'.join(str(p) for p in err['loc']) or 'ligne'} : {french_message(err)}"
                for err in exc.errors()
            )
        if errors:
            report.errors.append(ImportRowError(line=line_no, errors=errors))
            continue
        if report.errors:
            continue  # import refusé de toute façon : on se contente de valider la suite

        if current is None:
            asset = create_asset(db, body, user, ip)  # type: ignore[arg-type]
            existing[asset.name] = asset
            report.created += 1
        else:
            asset = current
            changed = update_asset(db, asset, body, user, ip)  # type: ignore[arg-type]
            if changed:
                report.updated += 1
            else:
                report.unchanged += 1
        db.flush()
        for service_id in service_ids:
            linked = db.scalar(
                select(ServiceAsset.id).where(
                    ServiceAsset.service_id == service_id, ServiceAsset.asset_id == asset.id
                )
            )
            if linked is None:
                db.add(ServiceAsset(org_id=org_id, service_id=service_id, asset_id=asset.id))

    if rows == 0 and not report.errors:
        report.errors.append(ImportRowError(line=2, errors=["aucune ligne de données"]))
    if not report.errors:
        db.flush()
        audit.record(
            db,
            org_id=org_id,
            user_id=user.id,
            action="asset.import",
            entity_type="asset",
            payload={
                "created": report.created,
                "updated": report.updated,
                "unchanged": report.unchanged,
                "dry_run": dry_run,
            },
            ip=ip,
        )
    return report
