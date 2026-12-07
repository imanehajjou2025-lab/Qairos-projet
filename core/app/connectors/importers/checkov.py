"""Importeur Checkov (JSON natif ou SARIF) : non-conformités d'infrastructure as code."""

import json
from typing import Any

from app.connectors.importers import sarif
from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "checkov-json 1.0"
SEVERITY = {"CRITICAL": "critical", "HIGH": "high", "MEDIUM": "medium", "LOW": "low"}


def _obs(ctx: FileContext, check_id: str, name: str, resource: str, severity: str, extra: dict):
    return ObservationIn(
        source_tool="checkov", connector_version=VERSION, type="configuration",
        target=ctx.spec.target, identifier=f"{check_id}:{resource}"[:200], title=name[:300],
        severity=severity, confidence="high",
        normalized={"check_id": check_id, "resource": resource, "evidence": "iac-scan", **extra},
        raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
    )  # fmt: skip


def parse(ctx: FileContext) -> list[ObservationIn]:
    doc = sarif.load(ctx.content)
    if doc is not None:
        return [
            _obs(ctx, r["rule"], r["message"] or r["rule"], f"{r['file']}:{r['line']}",
                 sarif.LEVEL.get(r["level"], "medium"), {"file": r["file"], "line": r["line"]})
            for r in sarif.results(doc)
        ]  # fmt: skip
    try:
        data: Any = json.loads(ctx.content)
    except ValueError as exc:
        raise ValueError(f"JSON Checkov invalide : {exc}") from exc
    reports = data if isinstance(data, list) else [data]
    if not reports or any(not isinstance(r, dict) or "check_type" not in r for r in reports):
        raise ValueError("Ce fichier n'est pas un rapport Checkov (« check_type » attendu)")
    out = []
    for rep in reports:
        for chk in (rep.get("results") or {}).get("failed_checks") or []:
            if not chk.get("check_id"):
                continue
            out.append(
                _obs(ctx, str(chk["check_id"]), str(chk.get("check_name") or chk["check_id"]),
                     str(chk.get("resource") or chk.get("file_path") or "?"),
                     SEVERITY.get(str(chk.get("severity") or "").upper(), "medium"),
                     {"file": chk.get("file_path"), "lines": chk.get("file_line_range"),
                      "framework": rep["check_type"], "guideline": chk.get("guideline")})
            )  # fmt: skip
    return out
