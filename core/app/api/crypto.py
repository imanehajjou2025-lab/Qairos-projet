import hashlib
import json
import uuid

from fastapi import APIRouter, File, Query, Request, Response, UploadFile, status
from sqlalchemy import select

from app.connectors.code import MAX_UPLOAD, CodeScanError, scan_code
from app.deps import Collector, CurrentOrg, DbSession, client_ip, get_in_org
from app.errors import unprocessable
from app.models import Asset, CryptoAsset, MatchType, ObservationMatch, Task, TaskStatus
from app.schemas.crypto import (
    CodeScanResult,
    CryptoAssetOut,
    CryptoScanRequest,
    ScanTarget,
    TaskAccepted,
)
from app.services import audit
from app.services.crypto.cbom import build_cbom
from app.services.crypto.classify import PqcStatus
from app.services.crypto.inventory import sync_inventory, to_observation
from app.services.ingestion import ensure_in_scope, load_active_scope, store_observations
from app.services.scope import check_target

router = APIRouter(prefix="/crypto", tags=["cryptographie (Q-CLOCK)"])


def _default_targets(db: DbSession, org_id: uuid.UUID, scope) -> list[ScanTarget]:  # type: ignore[no-untyped-def]
    """Actifs du périmètre : premier identifiant (FQDN, hostname, IP) autorisé, TLS et SSH."""
    targets: list[ScanTarget] = []
    for asset in db.scalars(
        select(Asset).where(Asset.org_id == org_id, Asset.archived.is_(False)).order_by(Asset.name)
    ):
        for host in (asset.fqdn, asset.hostname, None if asset.ip is None else str(asset.ip)):
            if host and check_target(scope.targets, scope.exclusions, host).allowed:
                targets += [
                    ScanTarget(host=host, protocol="tls"),
                    ScanTarget(host=host, protocol="ssh"),
                ]
                break
    return targets[:100]


@router.post("/scan", response_model=TaskAccepted, status_code=status.HTTP_202_ACCEPTED)
def crypto_scan(
    body: CryptoScanRequest, request: Request, db: DbSession, user: Collector
) -> TaskAccepted:
    """Lance un scan TLS / SSH en tâche de fond (202 + identifiant de tâche)."""
    scope = load_active_scope(db, body.scope_id, user.org_id)
    targets = body.targets if body.targets is not None else _default_targets(db, user.org_id, scope)
    if not targets:
        raise unprocessable("Aucune cible à scanner dans ce périmètre")
    ensure_in_scope(scope, [t.host for t in targets])
    task = Task(
        org_id=user.org_id,
        kind="crypto_scan",
        status=TaskStatus.PENDING,
        created_by=user.id,
        params={
            "scope_id": str(scope.id),
            "targets": [t.model_dump() for t in targets],
        },
    )
    db.add(task)
    db.flush()
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="crypto.scan_requested",
        entity_type="task",
        entity_id=task.id,
        payload={"scope": scope.name, "targets": len(targets)},
        ip=client_ip(request),
    )
    db.commit()

    from app.tasks.crypto import crypto_scan as crypto_scan_task

    crypto_scan_task.delay(str(task.id))
    db.refresh(task)
    return TaskAccepted(task_id=task.id, status=task.status, targets=len(targets))


@router.get("/assets", response_model=list[CryptoAssetOut])
def list_crypto_assets(
    db: DbSession,
    org_id: CurrentOrg,
    asset_id: uuid.UUID | None = None,
    pqc_status: PqcStatus | None = None,
    quantum_vulnerable: bool | None = None,
    protocol: str | None = None,
    include_retired: bool = Query(default=False, description="Inclure les éléments migrés"),
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
) -> list[CryptoAsset]:
    stmt = select(CryptoAsset).where(CryptoAsset.org_id == org_id)
    if not include_retired:
        stmt = stmt.where(CryptoAsset.retired_at.is_(None))
    if asset_id is not None:
        stmt = stmt.where(CryptoAsset.asset_id == asset_id)
    if pqc_status is not None:
        stmt = stmt.where(CryptoAsset.pqc_status == pqc_status)
    if quantum_vulnerable is not None:
        stmt = stmt.where(CryptoAsset.quantum_vulnerable.is_(quantum_vulnerable))
    if protocol:
        stmt = stmt.where(CryptoAsset.protocol == protocol)
    stmt = stmt.order_by(
        CryptoAsset.target, CryptoAsset.port, CryptoAsset.usage, CryptoAsset.algorithm
    )
    return list(db.scalars(stmt.limit(limit).offset(offset)))


@router.get("/cbom")
def cbom(db: DbSession, org_id: CurrentOrg, asset_id: uuid.UUID | None = None) -> Response:
    """CBOM CycloneDX 1.6 (JSON) de l'organisation, ou d'un seul actif."""
    if asset_id is not None:
        get_in_org(db, Asset, asset_id, org_id)
    return Response(
        json.dumps(build_cbom(db, org_id, asset_id), ensure_ascii=False, indent=2),
        media_type="application/vnd.cyclonedx+json",
        headers={"Content-Disposition": 'inline; filename="cbom.cdx.json"'},
    )


@router.post("/code-scan", response_model=CodeScanResult)
def code_scan(
    request: Request,
    db: DbSession,
    user: Collector,
    asset_id: uuid.UUID = Query(description="Actif (application) auquel appartient le code"),
    file: UploadFile = File(description="Fichier source ou archive .zip (5 Mo maximum)"),
) -> CodeScanResult:
    """Analyse simple du code (expressions régulières, sans exécution) d'un actif."""
    asset = get_in_org(db, Asset, asset_id, user.org_id)
    if asset.archived:
        raise unprocessable("Actif archivé")
    content = file.file.read(MAX_UPLOAD + 1)
    try:
        findings = scan_code(file.filename or "source.txt", content)
    except CodeScanError as exc:
        raise unprocessable(f"Analyse impossible : {exc}") from None

    # Pas de cible réseau : l'observation est rattachée directement à l'actif analysé.
    target = f"code-{asset.id.hex[:16]}"
    digest = hashlib.sha256(content).hexdigest()
    items = [
        to_observation(f, target, None, "code-scan", raw_ref=file.filename, sha256=digest)
        for f in findings
    ]
    stored = store_observations(db, user, items, None)
    for _, obs, _ in stored.items:
        exists = db.scalar(
            select(ObservationMatch.id).where(
                ObservationMatch.observation_id == obs.id, ObservationMatch.asset_id == asset.id
            )
        )
        if exists is None:
            db.add(
                ObservationMatch(
                    org_id=user.org_id,
                    observation_id=obs.id,
                    asset_id=asset.id,
                    match_type=MatchType.CONFIRMED,
                    reason="analyse du code de l'actif",
                )
            )
    db.flush()
    pairs = [(findings[index], obs) for index, obs, _ in stored.items]
    counts = sync_inventory(db, user.org_id, target, None, "code", pairs)
    audit.record(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action="crypto.code_scan",
        entity_type="asset",
        entity_id=asset.id,
        payload={"file": file.filename, "sha256": digest, "findings": len(findings)},
        ip=client_ip(request),
    )
    db.commit()
    return CodeScanResult(
        findings=len(findings),
        quantum_vulnerable=sum(1 for f in findings if f.classification.quantum_vulnerable),
        observations_created=stored.created,
        observations_updated=stored.updated,
        inventory=counts,
    )


@router.get("/weaknesses")
def classical_weaknesses(db: DbSession, org_id: CurrentOrg) -> list[dict[str, object]]:
    """Faiblesses cryptographiques classiques (indépendantes du quantique) : AES-128, SHA-1…"""
    rows = db.scalars(
        select(CryptoAsset)
        .where(
            CryptoAsset.org_id == org_id,
            CryptoAsset.retired_at.is_(None),
            CryptoAsset.classical_weakness.is_not(None),
        )
        .order_by(CryptoAsset.target, CryptoAsset.port)
    )
    return [
        {
            "asset_id": r.asset_id,
            "target": r.target,
            "port": r.port,
            "protocol": r.protocol,
            "algorithm": r.algorithm,
            "weakness": r.classical_weakness,
        }  # fmt: skip
        for r in rows
    ]


@router.get("/pqc-readiness")
def pqc_readiness(db: DbSession, org_id: CurrentOrg) -> dict[str, object]:
    """Préparation à la cryptographie post-quantique : part des éléments déjà protégés
    (hybrides ou PQC) parmi ceux qui sont concernés, globalement et par actif."""
    rows = list(
        db.scalars(
            select(CryptoAsset).where(
                CryptoAsset.org_id == org_id, CryptoAsset.retired_at.is_(None)
            )
        )
    )
    per_asset: dict[object, dict[str, int]] = {}
    totals = {"vulnerable": 0, "hybrid": 0, "pqc": 0, "not_applicable": 0}
    for r in rows:
        slot = per_asset.setdefault(r.asset_id, dict.fromkeys(totals, 0))
        slot[r.pqc_status.value] += 1
        totals[r.pqc_status.value] += 1

    def ratio(c: dict[str, int]) -> float | None:
        concerned = c["vulnerable"] + c["hybrid"] + c["pqc"]
        return None if concerned == 0 else round((c["hybrid"] + c["pqc"]) / concerned, 3)

    return {
        "total": len(rows),
        "counts": totals,
        "readiness": ratio(totals),
        "assets": [{"asset_id": a, **c, "readiness": ratio(c)} for a, c in per_asset.items()],
    }
