"""Importeur Greenbone / OpenVAS (export XML d'un rapport) : vulnérabilités par hôte."""

from defusedxml import ElementTree as ET

from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "openvas-xml 1.0"


def _sev(score: float) -> str:
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    return "low" if score > 0 else "info"


def parse(ctx: FileContext) -> list[ObservationIn]:
    try:
        root = ET.fromstring(ctx.content)
    except ET.ParseError as exc:
        raise ValueError(f"XML OpenVAS invalide : {exc}") from exc
    results = list(root.iter("result"))
    if root.tag not in ("report", "get_reports_response") and not results:
        raise ValueError("Ce fichier n'est pas un rapport Greenbone (report / result attendus)")
    out: list[ObservationIn] = []
    for res in results:
        host = (res.findtext("host") or "").strip()
        nvt = res.find("nvt")
        if not host or nvt is None:
            continue
        try:
            score = float(res.findtext("severity") or 0)
        except ValueError:
            score = 0.0
        cves = [r.get("id") for r in nvt.iterfind("refs/ref") if (r.get("type") or "") == "cve"]
        port_text = (res.findtext("port") or "").split("/")[0]
        port = int(port_text) if port_text.isdigit() and 1 <= int(port_text) <= 65535 else None
        out.append(
            ObservationIn(
                source_tool="openvas", connector_version=VERSION, type="vulnerability",
                target=host, port=port, identifier=nvt.get("oid") or (cves[0] if cves else "nvt"),
                title=(nvt.findtext("name") or "Vulnérabilité")[:300],
                severity=_sev(score), confidence="medium",
                normalized={"cves": [c for c in cves if c], "cvss": score,
                            "qod": res.findtext("qod/value"), "evidence": "network-scan"},
                raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
            )
        )  # fmt: skip
    return out
