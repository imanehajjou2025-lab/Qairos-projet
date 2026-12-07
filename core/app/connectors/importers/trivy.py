"""Importeur Trivy (`trivy ... -f json`) : paquets installés et vulnérabilités."""

import json

from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "trivy-json 1.0"
SEVERITY = {"CRITICAL": "critical", "HIGH": "high", "MEDIUM": "medium", "LOW": "low"}


def parse(ctx: FileContext) -> list[ObservationIn]:
    try:
        doc = json.loads(ctx.content)
    except ValueError as exc:
        raise ValueError(f"JSON Trivy invalide : {exc}") from exc
    if not isinstance(doc, dict) or "Results" not in doc and "SchemaVersion" not in doc:
        raise ValueError("Ce fichier n'est pas un rapport Trivy (SchemaVersion / Results attendus)")
    target = ctx.spec.target
    out: list[ObservationIn] = []
    for result in doc.get("Results") or []:
        for pkg in result.get("Packages") or []:
            name, version = pkg.get("Name"), pkg.get("Version")
            if not name:
                continue
            out.append(
                ObservationIn(
                    source_tool="trivy", connector_version=VERSION, type="software",
                    target=target, identifier=f"{name}", title=f"{name} {version or ''}".strip(),
                    severity="info", confidence="high",
                    normalized={"product": name, "version": version, "evidence": "package-manager",
                                "class": result.get("Class"), "source": result.get("Target")},
                    raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
                )
            )  # fmt: skip
        for vuln in result.get("Vulnerabilities") or []:
            cve = vuln.get("VulnerabilityID")
            if not cve:
                continue
            out.append(
                ObservationIn(
                    source_tool="trivy", connector_version=VERSION, type="vulnerability",
                    target=target, identifier=f"{cve}:{vuln.get('PkgName', '')}",
                    title=(vuln.get("Title") or cve)[:300],
                    severity=SEVERITY.get(str(vuln.get("Severity", "")).upper(), "info"),
                    confidence="high",
                    normalized={"cve": cve, "product": vuln.get("PkgName"),
                                "installed_version": vuln.get("InstalledVersion"),
                                "fixed_version": vuln.get("FixedVersion"),
                                "evidence": "package-manager"},
                    raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
                )
            )  # fmt: skip
    return out
