"""Importeur Gitleaks (JSON natif ou SARIF) : secrets exposés dans un dépôt.

La valeur du secret n'est **jamais** conservée : seules la règle, le fichier, la ligne, une
empreinte (SHA-256 tronquée) et la longueur sont enregistrées.
"""

import hashlib
import json
from typing import Any

from app.connectors.importers import sarif
from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "gitleaks-json 1.0"


def _obs(
    ctx: FileContext, rule: str, desc: str, file: str | None, line: Any, extra: dict[str, Any]
):
    key = hashlib.sha256(f"{rule}|{file}|{line}".encode()).hexdigest()[:16]
    return ObservationIn(
        source_tool="gitleaks", connector_version=VERSION, type="secret",
        target=ctx.spec.target, identifier=f"{rule}:{key}", title=(desc or rule)[:300],
        severity="high", confidence="medium",
        normalized={"rule": rule, "file": file, "line": line, "evidence": "secret-scan", **extra},
        raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
    )  # fmt: skip


def parse(ctx: FileContext) -> list[ObservationIn]:
    doc = sarif.load(ctx.content)
    if doc is not None:
        return [
            _obs(ctx, r["rule"], r["message"], r["file"], r["line"], {}) for r in sarif.results(doc)
        ]
    try:
        data = json.loads(ctx.content)
    except ValueError as exc:
        raise ValueError(f"JSON Gitleaks invalide : {exc}") from exc
    if not isinstance(data, list) or any(
        not isinstance(i, dict) or "RuleID" not in i for i in data
    ):
        raise ValueError("Ce fichier n'est pas un rapport Gitleaks (liste de « RuleID » attendue)")
    out = []
    for item in data:
        secret = str(item.get("Secret") or "")
        extra = {
            "secret_sha256": hashlib.sha256(secret.encode()).hexdigest()[:16] if secret else None,
            "secret_length": len(secret),
            "commit": item.get("Commit"),
        }
        out.append(
            _obs(ctx, str(item["RuleID"]), str(item.get("Description") or ""),
                 item.get("File"), item.get("StartLine"), extra)
        )  # fmt: skip
    return out
