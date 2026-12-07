"""Lecture minimale de SARIF 2.1.0 (Gitleaks, Checkov) : résultats avec règle, message, lieu."""

import json
from typing import Any

LEVEL = {"error": "high", "warning": "medium", "note": "low", "none": "info"}


def load(content: bytes) -> dict[str, Any] | None:
    """Renvoie le document SARIF, ou None si le contenu n'en est pas un."""
    try:
        doc = json.loads(content)
    except ValueError:
        return None
    if isinstance(doc, dict) and isinstance(doc.get("runs"), list) and "version" in doc:
        return doc
    return None


def results(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Résultats aplatis : {rule, message, level, file, line}."""
    out: list[dict[str, Any]] = []
    for run in doc.get("runs", []):
        for res in run.get("results") or []:
            loc = ((res.get("locations") or [{}])[0]).get("physicalLocation") or {}
            out.append(
                {
                    "rule": str(res.get("ruleId") or "regle"),
                    "message": str((res.get("message") or {}).get("text") or "")[:300],
                    "level": str(res.get("level") or "warning"),
                    "file": (loc.get("artifactLocation") or {}).get("uri"),
                    "line": (loc.get("region") or {}).get("startLine"),
                }
            )
    return out
