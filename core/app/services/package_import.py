"""Import des paquets de laboratoire (contracts/lab-package.md) : ZIP sûr, empreintes, périmètre.

Chaque fichier du manifeste est traité indépendamment : un fichier refusé n'empêche pas les
autres. Le fichier brut est toujours conservé comme preuve (si son empreinte est correcte),
puis transmis à l'importeur de son outil. Les importeurs s'enregistrent avec `register_importer` ;
sans importeur, le fichier est conservé mais signalé « non traité ».
"""

import hashlib
import io
import json
import stat
import uuid
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    EvidenceKind,
    EvidenceSource,
    ImportBatch,
    ImportStatus,
    Scope,
    Task,
    TaskStatus,
    User,
)
from app.schemas.collect import ObservationIn
from app.services import audit
from app.services import evidence as evidence_svc
from app.services.ingestion import store_observations
from app.services.scope import check_target, normalize_host

SUPPORTED_SCHEMA = {"0.1"}
MAX_FILES = 500
MAX_RATIO = 200  # taux de compression au-delà duquel l'archive est suspecte (bombe ZIP)
DECLARED_ONLY = {"environment.json", "ad-export.json"}


class PackageError(Exception):
    """Paquet inutilisable dans son ensemble (archive invalide, manifeste absent ou faux)."""


class Campaign(BaseModel):
    kind: Literal["initial", "final", "periodic"]
    label: str | None = Field(default=None, max_length=200)
    snapshot: str | None = Field(default=None, max_length=200)


class ManifestFile(BaseModel):
    path: str = Field(min_length=1, max_length=300)
    tool: str = Field(min_length=1, max_length=50)
    tool_version: str | None = Field(default=None, max_length=50)
    target: str = Field(min_length=1, max_length=253)
    command: str | None = Field(default=None, max_length=1000)
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")

    @field_validator("tool")
    @classmethod
    def _tool(cls, value: str) -> str:
        return value.strip().lower()


class Manifest(BaseModel):
    schema_version: str
    organization_slug: str | None = None
    campaign: Campaign
    collected_at: datetime | None = None
    collected_by: str | None = Field(default=None, max_length=200)
    files: list[ManifestFile] = Field(max_length=MAX_FILES)


@dataclass
class FileContext:
    db: Session
    user: User
    scope: Scope
    spec: ManifestFile
    content: bytes


# Un importeur reçoit le contexte et renvoie des observations normalisées (cibles en périmètre).
Importer = Callable[[FileContext], list[ObservationIn]]
_importers: dict[str, Importer] = {}


def register_importer(tool: str, fn: Importer) -> None:
    _importers[tool.lower()] = fn


def unregister_importer(tool: str) -> None:
    _importers.pop(tool.lower(), None)


def is_safe_member(name: str) -> bool:
    if not name or name.startswith(("/", "\\")) or "\\" in name or "\x00" in name:
        return False
    parts = name.split("/")
    return all(part not in ("", ".", "..") for part in parts if part) and ":" not in parts[0]


def open_archive(data: bytes) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise PackageError("Archive ZIP invalide") from exc
    infos = archive.infolist()
    if len(infos) > MAX_FILES + 5:
        raise PackageError("Archive trop volumineuse (trop de fichiers)")
    limit = get_settings().max_package_mb * 2**20
    total = 0
    for info in infos:
        if not is_safe_member(info.filename.rstrip("/")):
            raise PackageError(f"Chemin dangereux dans l'archive : {info.filename!r}")
        if info.flag_bits & 0x1:
            raise PackageError("Archive chiffrée non acceptée")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise PackageError(f"Lien symbolique refusé : {info.filename!r}")
        total += info.file_size
        if info.compress_size and info.file_size / info.compress_size > MAX_RATIO * 5:
            raise PackageError("Taux de compression suspect (archive piégée ?)")
    if total > limit:
        raise PackageError(f"Contenu décompressé trop volumineux (maximum {limit // 2**20} Mo)")
    return archive


def read_member(archive: zipfile.ZipFile, name: str) -> bytes | None:
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.is_dir():
        return None
    # Lecture bornée : on ne fait pas confiance à la taille déclarée.
    with archive.open(info) as handle:
        data = handle.read(info.file_size + 1)
    return data if len(data) == info.file_size else None


def read_manifest(archive: zipfile.ZipFile) -> Manifest:
    raw = read_member(archive, "manifest.json")
    if raw is None:
        raise PackageError("manifest.json absent de l'archive")
    try:
        manifest = Manifest.model_validate(json.loads(raw))
    except (ValueError, ValidationError) as exc:
        raise PackageError(f"manifest.json invalide : {exc}") from exc
    if manifest.schema_version not in SUPPORTED_SCHEMA:
        raise PackageError(
            f"schema_version {manifest.schema_version} non pris en charge "
            f"(attendu : {', '.join(sorted(SUPPORTED_SCHEMA))})"
        )
    return manifest


def _result(spec: ManifestFile, outcome: str, reason: str | None = None, **extra: Any) -> dict:
    return {"path": spec.path, "tool": spec.tool, "target": spec.target, "outcome": outcome,
            "reason": reason, **extra}  # fmt: skip


def process_file(
    db: Session,
    user: User,
    scope: Scope,
    batch: ImportBatch,
    archive: zipfile.ZipFile,
    spec: ManifestFile,
) -> dict[str, Any]:
    if not is_safe_member(spec.path):
        return _result(spec, "rejected", "chemin dangereux")
    content = read_member(archive, spec.path)
    if content is None:
        return _result(spec, "rejected", "fichier absent de l'archive")
    actual = hashlib.sha256(content).hexdigest()
    if actual != spec.sha256.lower():
        return _result(spec, "rejected", "empreinte SHA-256 différente de celle du manifeste")
    try:
        target = normalize_host(spec.target)
    except ValueError:
        return _result(spec, "rejected", "cible invalide")
    decision = check_target(scope.targets, scope.exclusions, target)
    if not decision.allowed:
        return _result(spec, "rejected", f"cible hors périmètre ({decision.reason})")

    ev = evidence_svc.create_evidence(
        db,
        user,
        user.org_id,
        io.BytesIO(content),
        filename=spec.path.rsplit("/", 1)[-1],
        mime="application/octet-stream",
        title=f"{spec.tool} — {spec.target}",
        kind=EvidenceKind.TOOL_REPORT,
        source=EvidenceSource.IMPORT,
    )
    evidence_svc.add_link(db, user, ev, "scope", scope.id, "collected_in")
    base = {"evidence_id": str(ev.id), "sha256": actual}

    importer = _importers.get(spec.tool)
    if importer is None:
        return _result(spec, "skipped", "aucun importeur pour cet outil (fichier conservé)", **base)
    try:
        with db.begin_nested():
            observations = importer(FileContext(db, user, scope, spec, content))
            for item in observations:
                decision = check_target(scope.targets, scope.exclusions, item.target)
                if not decision.allowed:
                    raise ValueError(f"observation hors périmètre : {item.target}")
            stored = store_observations(db, user, observations, scope.id)
    except Exception as exc:  # noqa: BLE001 - un fichier illisible ne bloque pas le paquet
        return _result(spec, "failed", f"{type(exc).__name__}: {exc}"[:500], **base)
    return _result(spec, "imported", None, created=stored.created, updated=stored.updated, **base)


def run_import(db: Session, batch_id: uuid.UUID) -> ImportBatch:
    batch = db.get(ImportBatch, batch_id)
    assert batch is not None  # noqa: S101
    task = db.get(Task, batch.task_id) if batch.task_id else None
    user = db.get(User, batch.created_by) if batch.created_by else None
    scope = db.get(Scope, batch.scope_id) if batch.scope_id else None
    package = db.get(evidence_svc.Evidence, batch.package_evidence_id)
    batch.status = ImportStatus.RUNNING
    batch.started_at = datetime.now(UTC)
    if task:
        task.status, task.started_at = TaskStatus.RUNNING, batch.started_at
    db.commit()
    try:
        if user is None or scope is None or package is None:
            raise PackageError("Contexte d'import incomplet (utilisateur, périmètre ou archive)")
        data = b"".join(evidence_svc.iter_file(package))
        archive = open_archive(data)
        manifest = read_manifest(archive)
        batch.manifest = manifest.model_dump(mode="json")
        batch.campaign = manifest.campaign.model_dump()
        results = [process_file(db, user, scope, batch, archive, f) for f in manifest.files]
        listed = {f.path for f in manifest.files}
        for name in sorted(DECLARED_ONLY & {i.filename for i in archive.infolist()} - listed):
            content = read_member(archive, name)
            if content is not None:
                ev = evidence_svc.create_evidence(
                    db,
                    user,
                    user.org_id,
                    io.BytesIO(content),
                    filename=name,
                    mime="application/json",
                    title=name,
                    kind=EvidenceKind.DOCUMENT,
                    source=EvidenceSource.IMPORT,
                )
                results.append(
                    {
                        "path": name,
                        "tool": name.removesuffix(".json"),
                        "target": None,
                        "outcome": "skipped",
                        "evidence_id": str(ev.id),
                        "reason": "conservé ; son importeur arrive en phase 3A",
                    }  # fmt: skip
                )
        batch.results = results
        counts = {k: sum(1 for r in results if r["outcome"] == k) for k in
                  ("imported", "rejected", "failed", "skipped")}  # fmt: skip
        batch.files_total = len(results)
        batch.files_ok = counts["imported"]
        batch.files_failed = counts["rejected"] + counts["failed"]
        batch.files_skipped = counts["skipped"]
        if batch.files_failed and (batch.files_ok or batch.files_skipped):
            batch.status = ImportStatus.PARTIAL
        elif batch.files_failed:
            batch.status = ImportStatus.FAILED
        else:
            batch.status = ImportStatus.SUCCESS
        audit.record(
            db, org_id=batch.org_id, user_id=user.id, action="import.package",
            entity_type="import_batch", entity_id=batch.id,
            payload={"status": batch.status.value, **counts}, ip=None,
        )  # fmt: skip
    except PackageError as exc:
        db.rollback()
        batch = db.get(ImportBatch, batch_id)  # type: ignore[assignment]
        batch.status, batch.error = ImportStatus.FAILED, str(exc)
    except Exception as exc:  # noqa: BLE001 - l'erreur est enregistrée, jamais perdue
        db.rollback()
        batch = db.get(ImportBatch, batch_id)  # type: ignore[assignment]
        batch.status, batch.error = ImportStatus.FAILED, f"{type(exc).__name__}: {exc}"[:500]
    batch.finished_at = datetime.now(UTC)
    task = db.get(Task, batch.task_id) if batch.task_id else None
    if task:
        failed = batch.status == ImportStatus.FAILED
        task.status = TaskStatus.FAILURE if failed else TaskStatus.SUCCESS
        task.error = batch.error
        task.result = {"import_id": str(batch.id), "status": batch.status.value}
        task.finished_at = batch.finished_at
    db.commit()
    return batch
