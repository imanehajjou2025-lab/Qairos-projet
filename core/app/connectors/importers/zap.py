"""Importeur OWASP ZAP (rapport JSON, `zap-baseline.py -J` / `traditional-json`) : alertes web."""

import json

from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "zap-json 1.0"
RISK = {"0": "info", "1": "low", "2": "medium", "3": "high"}
CONFIDENCE = {"0": "low", "1": "low", "2": "medium", "3": "high", "4": "high"}  # 0 = faux positif


def parse(ctx: FileContext) -> list[ObservationIn]:
    try:
        doc = json.loads(ctx.content)
    except ValueError as exc:
        raise ValueError(f"JSON ZAP invalide : {exc}") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("site"), list):
        raise ValueError("Ce fichier n'est pas un rapport ZAP (clé « site » attendue)")
    out: list[ObservationIn] = []
    for site in doc["site"]:
        host = str(site.get("@host") or "").strip()
        port_text = str(site.get("@port") or "")
        port = int(port_text) if port_text.isdigit() and 1 <= int(port_text) <= 65535 else None
        if not host:
            continue
        for alert in site.get("alerts") or []:
            plugin = str(alert.get("pluginid") or alert.get("alertRef") or "").strip()
            if not plugin:
                continue
            instances = alert.get("instances") or []
            out.append(
                ObservationIn(
                    source_tool="zap", connector_version=VERSION, type="vulnerability",
                    target=host, port=port, identifier=f"zap-{plugin}",
                    title=str(alert.get("alert") or alert.get("name") or "Alerte ZAP")[:300],
                    severity=RISK.get(str(alert.get("riskcode")), "info"),
                    confidence=CONFIDENCE.get(str(alert.get("confidence")), "medium"),
                    normalized={
                        "cwe": alert.get("cweid"),
                        "wasc": alert.get("wascid"),
                        "instances": len(instances),
                        "uris": sorted({str(i.get("uri")) for i in instances if i.get("uri")})[:10],
                        "evidence": "web-scan",
                    },
                    raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
                )
            )  # fmt: skip
    return out
