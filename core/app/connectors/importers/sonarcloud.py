# ruff: noqa: E501
"""Importeur SonarCloud (réponse de `GET /api/issues/search`, enveloppée {projectKey, issues[]}).

Seuls les problèmes de sécurité (VULNERABILITY, SECURITY_HOTSPOT) et les BUG deviennent des observations ;
les CODE_SMELL (dette technique) sont ignorés : ils ne relèvent pas du risque cyber. Aucun extrait de code
n'est conservé : fichier, ligne, règle, sévérité. Le jeton SonarCloud n'apparaît jamais dans le rapport."""

import json

from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "sonarcloud-issues 1.0"
SEVERITY = {"BLOCKER": "critical", "CRITICAL": "high", "MAJOR": "medium", "MINOR": "low", "INFO": "info"}
TYPES = {"VULNERABILITY": "vulnerability", "SECURITY_HOTSPOT": "vulnerability", "BUG": "alert"}


def parse(ctx: FileContext) -> list[ObservationIn]:
    try:
        doc = json.loads(ctx.content)
    except ValueError as exc:
        raise ValueError(f"JSON SonarCloud invalide : {exc}") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("issues"), list):
        raise ValueError("Ce fichier n'est pas une réponse SonarCloud (clé « issues » attendue)")
    out: list[ObservationIn] = []
    for issue in doc["issues"]:
        otype = TYPES.get(str(issue.get("type")))
        rule, key = str(issue.get("rule") or ""), str(issue.get("key") or "")
        if otype is None or not rule or not key:
            continue
        comp = str(issue.get("component") or "")
        file = comp.split(":", 1)[-1]
        out.append(
            ObservationIn(
                source_tool="sonarcloud", connector_version=VERSION, type=otype,  # type: ignore[arg-type]
                target=ctx.spec.target, identifier=f"{rule}:{key}"[:200],
                title=str(issue.get("message") or rule)[:300],
                severity=SEVERITY.get(str(issue.get("severity")), "medium"),  # type: ignore[arg-type]
                confidence="medium",
                normalized={"rule": rule, "sonar_type": issue.get("type"), "file": file, "line": issue.get("line"),
                            "status": issue.get("status"), "project": doc.get("projectKey"), "evidence": "sast"},
                raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
            )
        )
    return out
