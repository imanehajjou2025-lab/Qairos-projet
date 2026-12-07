"""Importeur Nmap (`nmap -oX`) : services exposés, logiciels détectés, hôtes vus."""

from defusedxml import ElementTree as ET

from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

VERSION = "nmap-xml 1.0"


def _obs(**kw) -> ObservationIn:
    return ObservationIn(source_tool="nmap", connector_version=VERSION, **kw)


def parse(ctx: FileContext) -> list[ObservationIn]:
    try:
        root = ET.fromstring(ctx.content)
    except ET.ParseError as exc:
        raise ValueError(f"XML Nmap invalide : {exc}") from exc
    if root.tag != "nmaprun":
        raise ValueError("Ce fichier n'est pas un rapport Nmap (élément racine nmaprun attendu)")
    out: list[ObservationIn] = []
    for host in root.iter("host"):
        status = host.find("status")
        if status is not None and status.get("state") != "up":
            continue
        address = None
        for addr in host.findall("address"):
            if addr.get("addrtype") in ("ipv4", "ipv6"):
                address = addr.get("addr")
        names = [h.get("name") for h in host.iterfind("hostnames/hostname") if h.get("name")]
        target = address or (names[0] if names else None)
        if not target:
            continue
        for port in host.iterfind("ports/port"):
            state = port.find("state")
            if state is None or state.get("state") != "open":
                continue
            number, proto = int(port.get("portid", "0")), port.get("protocol", "tcp")
            if not 1 <= number <= 65535:
                continue
            svc = port.find("service")
            name = svc.get("name") if svc is not None else None
            product = svc.get("product") if svc is not None else None
            version = svc.get("version") if svc is not None else None
            cpes = [c.text for c in svc.findall("cpe") if c.text] if svc is not None else []
            info = {
                "protocol": proto,
                "service": name,
                "product": product,
                "version": version,
                "cpe": cpes,
                "hostnames": names,
                "method": svc.get("method") if svc is not None else None,
            }
            out.append(
                _obs(
                    type="exposure",
                    target=target,
                    port=number,
                    identifier=f"{proto}/{number}",
                    title=f"Port {number}/{proto} ouvert ({name or 'service inconnu'})",
                    severity="info",
                    confidence="high",
                    normalized=info,
                    raw_ref=ctx.spec.path,
                    sha256=ctx.spec.sha256.lower(),
                )
            )
            if product:
                out.append(
                    _obs(
                        type="software",
                        target=target,
                        port=number,
                        identifier=f"{product}",
                        title=f"{product} {version or ''}".strip(),
                        severity="info",
                        # Version lue sur une bannière : à confirmer (cf. Q-THREAT).
                        confidence="medium" if version else "low",
                        normalized={
                            "product": product,
                            "version": version,
                            "cpe": cpes,
                            "evidence": "banner",
                        },  # fmt: skip
                        raw_ref=ctx.spec.path,
                        sha256=ctx.spec.sha256.lower(),
                    )
                )
    return out
