# ruff: noqa: E501
"""Ancrage externe du registre : témoins hors du périmètre de la base et de l'hôte du Core.

Pourquoi : un attaquant maître de PostgreSQL, des fichiers de preuves et des clés peut réécrire tout
le registre de façon cohérente ; aucune vérification interne ne le voit. À chaque scellement (et à
chaque événement de clé, plus un battement périodique), un enregistrement minimal est publié dans des
puits indépendants : un dépôt Git distant **en ajout seul** et/ou une autorité d'horodatage RFC 3161.
La table `ledger_anchors` n'est qu'un index de confort : la vérification externe relit les puits.

L'indisponibilité d'un puits n'empêche jamais de sceller : l'ancrage reste « pending », réessayé,
et signalé en retard. Seuls des enregistrements minimaux sont publiés (indices, empreintes, identifiants
de clés) : jamais de contenu de preuve ni de donnée personnelle.
"""

import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.engines.ledger import anchors as pure
from app.models import DomainEvent, LedgerAnchor, LedgerBlock, LedgerKey
from app.services import events

log = logging.getLogger(__name__)


class SinkError(RuntimeError):
    """Puits indisponible ou refus : l'ancrage sera retenté."""


# --- Enregistrements ---------------------------------------------------------------------------


def block_record(org_id: uuid.UUID, b: LedgerBlock) -> dict[str, Any]:
    return {"v": pure.RECORD_VERSION, "kind": "block", "org_id": str(org_id),
            "block_index": b.index, "block_hash": b.block_hash, "merkle_root": b.merkle_root,
            "key_id": b.key_id, "at": b.created_at.astimezone(UTC).isoformat()}  # fmt: skip


def key_record(org_id: uuid.UUID, k: LedgerKey, event: str) -> dict[str, Any]:
    return {"v": pure.RECORD_VERSION, "kind": "key", "org_id": str(org_id), "key_id": k.key_id,
            "public_key_sha256": hashlib.sha256(k.public_key).hexdigest(), "event": event,
            "at": datetime.now(UTC).isoformat()}  # fmt: skip


def heartbeat_record(db: Session, org_id: uuid.UUID) -> dict[str, Any] | None:
    head = db.scalar(
        select(LedgerBlock).where(LedgerBlock.org_id == org_id).order_by(LedgerBlock.index.desc())
    )
    if head is None:
        return None
    return {"v": pure.RECORD_VERSION, "kind": "heartbeat", "org_id": str(org_id),
            "block_index": head.index, "head_hash": head.block_hash,
            "at": datetime.now(UTC).isoformat()}  # fmt: skip


def sinks_enabled() -> list[str]:
    wanted = [s.strip() for s in get_settings().anchor_sinks.split(",")]
    return [s for s in wanted if s in ("git", "tsa")]


def enqueue(db: Session, org_id: uuid.UUID, record: dict[str, Any]) -> list[LedgerAnchor]:
    """Un ancrage « pending » par puits configuré (publication par la tâche Celery)."""
    rows = []
    for sink in sinks_enabled():
        row = LedgerAnchor(
            org_id=org_id, kind=record["kind"], block_index=record.get("block_index"),
            head_hash=record.get("block_hash") or record.get("head_hash"),
            merkle_root=record.get("merkle_root"), key_id=record.get("key_id"),
            event=record.get("event"), record=record, record_sha256=pure.record_sha256(record),
            sink=sink, status="pending",
        )  # fmt: skip
        db.add(row)
        rows.append(row)
    return rows


# --- Puits Git en ajout seul -------------------------------------------------------------------


def _git(args: list[str], cwd: Path | None = None, timeout: int = 60) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "echo"}
    try:
        out = subprocess.run(  # noqa: S603 - arguments fixes, pas de shell
            ["git", *args],  # noqa: S607
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SinkError(f"git indisponible : {type(exc).__name__}") from exc
    if out.returncode != 0:
        raise SinkError(f"git {args[0]} : {out.stderr.strip()[:200]}")
    return out.stdout


def _git_path(record: dict[str, Any]) -> str:
    org = record["org_id"]
    if record["kind"] == "block":
        return f"{org}/blocks/{record['block_index']:010d}-{record['block_hash'][:16]}.json"
    if record["kind"] == "key":
        stamp = record["at"].replace(":", "").replace("+", "")
        return f"{org}/keys/{stamp}-{record['event']}-{record['key_id'][:16]}.json"
    return f"{org}/heartbeats/{record['at'].replace(':', '').replace('+', '')}.json"


def _git_workdir() -> Path:
    s = get_settings()
    if not s.anchor_git_remote:
        raise SinkError("ANCHOR_GIT_REMOTE non configuré")
    wd = Path(s.anchor_git_dir)
    if not (wd / ".git").exists():
        wd.parent.mkdir(parents=True, exist_ok=True)
        _git(["init", "-q", "-b", s.anchor_git_branch, str(wd)])
        _git(["remote", "add", "origin", s.anchor_git_remote], cwd=wd)
    return wd


def git_publish(record: dict[str, Any]) -> str:
    """Un commit par ancrage, poussé en fast-forward uniquement (jamais de force)."""
    s = get_settings()
    wd = _git_workdir()
    branch = s.anchor_git_branch
    _git(["fetch", "-q", "origin"], cwd=wd)
    remote_has_branch = bool(_git(["ls-remote", "--heads", "origin", branch], cwd=wd).strip())
    if remote_has_branch:
        _git(["checkout", "-q", "-B", branch, f"origin/{branch}"], cwd=wd)
    path = wd / _git_path(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pure.canonical(record) + b"\n")
    _git(["add", str(path.relative_to(wd))], cwd=wd)
    status = _git(["status", "--porcelain"], cwd=wd)
    if status.strip():
        _git(["-c", "user.name=qairos-anchor", "-c", "user.email=anchor@qairos.invalid",
              "-c", "commit.gpgsign=false", "commit", "-q", "-m",
              f"anchor {record['kind']} {record['org_id'][:8]}"], cwd=wd)  # fmt: skip
    _git(["push", "-q", "origin", f"HEAD:{branch}"], cwd=wd)  # refusé si non fast-forward
    return _git(["rev-parse", "HEAD"], cwd=wd).strip()


def git_read_all(org_id: uuid.UUID) -> list[dict[str, Any]]:
    """Relit les enregistrements depuis le dépôt DISTANT (fetch frais), pas la copie locale."""
    s = get_settings()
    wd = _git_workdir()
    _git(["fetch", "-q", "origin"], cwd=wd)
    ref = f"origin/{s.anchor_git_branch}"
    if not _git(["ls-remote", "--heads", "origin", s.anchor_git_branch], cwd=wd).strip():
        return []
    names = _git(["ls-tree", "-r", "--name-only", ref, f"{org_id}/"], cwd=wd).split()
    records = []
    for name in names:
        try:
            records.append(json.loads(_git(["show", f"{ref}:{name}"], cwd=wd)))
        except ValueError:
            continue  # fichier étranger : ignoré
    return records


# --- Puits RFC 3161 ----------------------------------------------------------------------------


def _der(tag: int, payload: bytes) -> bytes:
    n = len(payload)
    length = (
        bytes([n])
        if n < 128
        else (b"\x81" + bytes([n]) if n < 256 else b"\x82" + n.to_bytes(2, "big"))
    )
    return bytes([tag]) + length + payload


def tsa_request(digest: bytes, nonce: int) -> bytes:
    """TimeStampReq (RFC 3161) pour une empreinte SHA-256, avec nonce et demande de certificat."""
    sha256_oid = bytes.fromhex("0609608648016503040201")
    imprint = _der(0x30, _der(0x30, sha256_oid + b"\x05\x00") + _der(0x04, digest))
    nonce_der = _der(0x02, nonce.to_bytes((nonce.bit_length() + 8) // 8, "big"))
    return _der(0x30, b"\x02\x01\x01" + imprint + nonce_der + b"\x01\x01\xff")


def tsa_check_response(response: bytes, digest: bytes) -> None:
    """Contrôle de forme : statut « granted », empreinte présente. La signature CMS et la chaîne sont
    validées par `tsa_verify` (openssl ts -verify) dès que ANCHOR_TSA_CA_FILE est configuré."""
    if len(response) < 10 or response[0] != 0x30:
        raise SinkError("réponse TSA illisible")
    # SEQUENCE { SEQUENCE { INTEGER status ... } ... } : on lit le premier INTEGER
    i = 1 + (1 if response[1] < 128 else 1 + (response[1] & 0x7F))
    if response[i] != 0x30:
        raise SinkError("réponse TSA inattendue")
    j = i + 1 + (1 if response[i + 1] < 128 else 1 + (response[i + 1] & 0x7F))
    if response[j] != 0x02:
        raise SinkError("statut TSA illisible")
    status = response[j + 2]
    if status not in (0, 1):
        raise SinkError(f"TSA : horodatage refusé (statut {status})")
    if b"\x04\x20" + digest not in response:
        raise SinkError("TSA : l'empreinte horodatée ne correspond pas")


def tsa_verify(token: bytes, digest: bytes, *, ca_file: str, untrusted_file: str = "",
               attime: int | None = None) -> None:
    """Validation cryptographique réelle d'une réponse RFC 3161 via `openssl ts -verify` :
    signature CMS, chaîne jusqu'à `ca_file`, usage « timeStamping » du certificat TSA,
    empreinte horodatée. Lève SinkError au moindre défaut (jamais de « valide par défaut »)."""
    if not ca_file or not Path(ca_file).is_file():
        raise SinkError("TSA : fichier d'autorités de confiance absent (ANCHOR_TSA_CA_FILE)")
    if shutil.which("openssl") is None:
        raise SinkError("TSA : binaire openssl introuvable, validation impossible")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "r.tsr"
        f.write_bytes(token)
        cmd = ["openssl", "ts", "-verify", "-digest", digest.hex(), "-in", str(f), "-CAfile", ca_file]
        if untrusted_file:
            cmd += ["-untrusted", untrusted_file]
        if attime is not None:
            cmd += ["-attime", str(attime)]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)  # noqa: S603
        except (subprocess.TimeoutExpired, OSError) as exc:
            raise SinkError(f"TSA : openssl inutilisable ({type(exc).__name__})") from exc
    if r.returncode != 0:
        detail = " ".join(ln for ln in (r.stderr or r.stdout).splitlines() if not ln.startswith("Using configuration"))
        raise SinkError("TSA : signature ou chaîne invalide (" + detail.strip()[-200:] + ")")


def tsa_publish(record_sha256: str) -> tuple[str, bytes]:
    s = get_settings()
    if not s.anchor_tsa_url:
        raise SinkError("ANCHOR_TSA_URL non configuré")
    digest = bytes.fromhex(record_sha256)
    try:
        resp = httpx.post(
            s.anchor_tsa_url, content=tsa_request(digest, int.from_bytes(os.urandom(8), "big") >> 1),
            headers={"Content-Type": "application/timestamp-query"},
            timeout=s.anchor_tsa_timeout_seconds,
        )  # fmt: skip
    except httpx.HTTPError as exc:
        raise SinkError(f"TSA injoignable : {type(exc).__name__}") from exc
    if resp.status_code != 200:
        raise SinkError(f"TSA : HTTP {resp.status_code}")
    tsa_check_response(resp.content, digest)
    if s.anchor_tsa_ca_file:
        tsa_verify(resp.content, digest, ca_file=s.anchor_tsa_ca_file,
                   untrusted_file=s.anchor_tsa_untrusted_file)
    return hashlib.sha256(resp.content).hexdigest(), resp.content


# --- Publication et reprise --------------------------------------------------------------------


def publish_pending(db: Session, limit: int = 50) -> dict[str, int]:
    """Publie les ancrages en attente ; un puits en panne laisse l'ancrage « pending » (réessayé)."""
    s = get_settings()
    rows = list(
        db.scalars(
            select(LedgerAnchor)
            .where(LedgerAnchor.status == "pending", LedgerAnchor.attempts < s.anchor_max_attempts)
            .order_by(LedgerAnchor.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    done = failed = 0
    for a in rows:
        try:
            if a.sink == "git":
                a.reference = git_publish(a.record)
            else:
                a.reference, a.token = tsa_publish(a.record_sha256)
            a.status, a.anchored_at, a.error = "anchored", datetime.now(UTC), None
            done += 1
        except SinkError as exc:
            a.attempts += 1
            a.error = str(exc)[:500]
            failed += 1
            log.warning("ancrage %s (%s) en attente : %s", a.id, a.sink, exc)
    db.commit()
    return {"anchored": done, "pending_retry": failed}


def enqueue_heartbeats(db: Session) -> int:
    """Battement quotidien : tête courante de chaque organisation ayant un registre."""
    n = 0
    for org_id in db.scalars(select(LedgerBlock.org_id).distinct()):
        rec = heartbeat_record(db, org_id)
        if rec is not None:
            n += len(enqueue(db, org_id, rec))
    db.commit()
    return n


# --- Vérification externe ----------------------------------------------------------------------


def verify_external(db: Session, org_id: uuid.UUID) -> dict[str, Any]:
    s = get_settings()
    sinks = sinks_enabled()
    if not sinks:
        return {"configured": False, "ok": True, "alerts": [], "warnings": [
            "aucun puits d'ancrage configuré (ANCHOR_SINKS) : le registre n'est pas protégé "
            "contre une réécriture complète par un attaquant maître de la base"]}  # fmt: skip
    blocks = [
        {
            "index": b.index,
            "block_hash": b.block_hash,
            "merkle_root": b.merkle_root,
            "key_id": b.key_id,
        }
        for b in db.scalars(select(LedgerBlock).where(LedgerBlock.org_id == org_id))
    ]
    keys = [{"key_id": k.key_id, "public_key_sha256": hashlib.sha256(k.public_key).hexdigest()}
            for k in db.scalars(select(LedgerKey).where(LedgerKey.org_id == org_id))]  # fmt: skip
    records: list[dict[str, Any]] = []
    sink_state: dict[str, str] = {}
    alerts: list[dict[str, Any]] = []
    warnings: list[str] = []
    if "git" in sinks:
        try:
            records = git_read_all(org_id)
            sink_state["git"] = "ok"
        except SinkError as exc:
            sink_state["git"] = f"indisponible : {exc}"
            warnings.append(f"puits Git indisponible, ancrage non relu ({exc})")
    if "tsa" in sinks:
        tokens = list(db.scalars(select(LedgerAnchor).where(
            LedgerAnchor.org_id == org_id, LedgerAnchor.sink == "tsa",
            LedgerAnchor.token.is_not(None))))  # fmt: skip
        bad = 0
        for a in tokens:
            if pure.record_sha256(a.record) != a.record_sha256 or b"\x04\x20" + bytes.fromhex(
                a.record_sha256) not in (a.token or b""):  # fmt: skip
                bad += 1
                alerts.append({"type": "jeton_tsa", "anchor_id": str(a.id),
                               "reason": "jeton d'horodatage incohérent avec l'enregistrement"})  # fmt: skip
        crypto = "non vérifiés cryptographiquement"
        if s.anchor_tsa_ca_file:
            crypto = "signature et chaîne vérifiées"
            for a in tokens:
                try:
                    tsa_verify(a.token or b"", bytes.fromhex(a.record_sha256),
                               ca_file=s.anchor_tsa_ca_file, untrusted_file=s.anchor_tsa_untrusted_file)
                except SinkError as exc:
                    bad += 1
                    alerts.append({"type": "jeton_tsa", "anchor_id": str(a.id), "reason": str(exc)})
        elif tokens:
            warnings.append("ANCHOR_TSA_CA_FILE absent : la signature des jetons RFC 3161 n'est pas validée")
        sink_state["tsa"] = f"{len(tokens)} jeton(s), {bad} incohérent(s), {crypto}"
        if "git" not in sinks:  # sans Git, les enregistrements viennent de l'index (moins fiable)
            records = [a.record for a in tokens]
    late = db.scalar(select(LedgerAnchor.id).where(
        LedgerAnchor.org_id == org_id, LedgerAnchor.status == "pending",
        LedgerAnchor.created_at < datetime.now(UTC) - timedelta(hours=1)).limit(1))  # fmt: skip
    if late:
        warnings.append("des ancrages sont en attente depuis plus d'une heure (puits indisponible)")
    result = pure.compare(records, blocks, keys, now=datetime.now(UTC),
                          heartbeat_max_age=timedelta(hours=s.anchor_heartbeat_max_age_hours))  # fmt: skip
    result["alerts"] = alerts + result["alerts"]
    result["warnings"] = warnings + result["warnings"]
    result["ok"] = not result["alerts"]
    return {"configured": True, "sinks": sink_state, **result}


# --- Abonnements aux événements du registre ----------------------------------------------------


@events.on("ledger.sealed")
def _anchor_sealed_block(db: Session, event: DomainEvent) -> None:
    if not sinks_enabled() or event.entity_id is None:
        return
    block = db.get(LedgerBlock, event.entity_id)
    if block is not None and block.org_id == event.org_id:
        enqueue(db, event.org_id, block_record(event.org_id, block))


@events.on("ledger.key")
def _anchor_key_event(db: Session, event: DomainEvent) -> None:
    if not sinks_enabled():
        return
    key = db.scalar(
        select(LedgerKey).where(
            LedgerKey.org_id == event.org_id, LedgerKey.key_id == event.payload.get("key_id")
        )
    )
    if key is not None:
        enqueue(db, event.org_id, key_record(event.org_id, key, str(event.payload.get("event"))))
