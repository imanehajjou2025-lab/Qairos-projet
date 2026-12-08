"""Importeur Trivy (`trivy ... -f json`) : paquets installés et vulnérabilités."""

import hashlib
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
        for mis in result.get("Misconfigurations") or []:
            if str(mis.get("Status", "FAIL")).upper() != "FAIL" or not mis.get("ID"):
                continue  # les contrôles réussis ne sont pas des observations
            cause = mis.get("CauseMetadata") or {}
            out.append(
                ObservationIn(
                    source_tool="trivy", connector_version=VERSION, type="configuration",
                    target=target, identifier=f"{mis['ID']}:{result.get('Target', '')}",
                    title=(mis.get("Title") or mis["ID"])[:300],
                    severity=SEVERITY.get(str(mis.get("Severity", "")).upper(), "info"),
                    confidence="high",
                    normalized={"rule": mis["ID"], "file": result.get("Target"),
                                "line": cause.get("StartLine"), "message": mis.get("Message"),
                                "resolution": mis.get("Resolution"), "iac_type": result.get("Type"),
                                "evidence": "iac-scan"},
                    raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
                )
            )  # fmt: skip
        for sec in result.get("Secrets") or []:
            rule = sec.get("RuleID")
            if not rule:
                continue
            line = sec.get("StartLine")
            key = hashlib.sha256(f"{rule}|{result.get('Target')}|{line}".encode()).hexdigest()[:16]
            out.append(  # la valeur du secret n'est jamais conservée
                ObservationIn(
                    source_tool="trivy", connector_version=VERSION, type="secret",
                    target=target, identifier=f"{rule}:{key}",
                    title=(sec.get("Title") or rule)[:300],
                    severity=SEVERITY.get(str(sec.get("Severity", "")).upper(), "high"),
                    confidence="medium",
                    normalized={"rule": rule, "file": result.get("Target"), "line": line,
                                "evidence": "secret-scan"},
                    raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
                )
            )  # fmt: skip
    return out
