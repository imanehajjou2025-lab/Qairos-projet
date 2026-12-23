"""Importeurs de reconnaissance passive : Amass (JSON lignes) et SpiderFoot (export JSON).

Ces deux outils découvrent des noms d'hôtes, des adresses et parfois des ports : ce sont des
observations d'exposition (surface d'attaque, M5). Elles restent à confiance « moyenne » : une
découverte passive n'est pas une preuve d'exposition active.

Sécurité : la cible déclarée dans le manifeste (domaine ou réseau) borne l'import. Tout nom ou toute
adresse qui n'en fait pas partie est ignoré, car le Core refuse un lot entier dès qu'une cible sort
du périmètre.

Statut de validation (23/12/2026, reconnaissance passive de nmap.org depuis Kali) :
- Amass 5.1.1 : validé sur la sortie réelle de `amass subs -names -ip` (3 noms). Amass 5 n'a plus de
  JSON ; le JSON des versions 3 et 4 n'est testé que sur des échantillons SYNTHÉTIQUES.
- SpiderFoot : validé sur un export JSON réel (294 événements, 52 noms). Un export interrompu avant son
  crochet final est refusé volontairement (JSON invalide), il ne faut pas importer un résultat incomplet.
- Les noms viennent de sfp_dnsresolve et de sources publiques : confiance « moyenne », jamais vérifiés."""

import ipaddress
import json
import re

from app.schemas.collect import ObservationIn
from app.services.package_import import FileContext

AMASS_VERSION = "amass-json 1.0"
AMASS_TEXT_VERSION = "amass-5-subs-text 1.0"
SPIDERFOOT_VERSION = "spiderfoot-json 1.0"
MAX_EVENTS = 100_000

_CVE_SEVERITY = {"CRITICAL": "critical", "HIGH": "high", "MEDIUM": "medium", "LOW": "low"}


def _declared(target: str) -> tuple[str, ipaddress.IPv4Network | ipaddress.IPv6Network | None]:
    """Cible déclarée : réseau (IP, CIDR) ou nom de domaine en minuscules sans point final."""
    value = target.strip().lower().rstrip(".").removeprefix("*.")
    try:
        return value, ipaddress.ip_network(value, strict=False)
    except ValueError:
        return value, None


def _host_in_target(host: str, declared: str, network) -> bool:
    host = host.strip().lower().rstrip(".")
    if not host:
        return False
    if network is not None:
        try:
            return ipaddress.ip_address(host) in network
        except ValueError:
            return False  # un nom ne se rattache pas à un réseau sans résolution (non faite ici)
    return host == declared or host.endswith("." + declared)


def _ip_in_target(ip: str, network) -> bool:
    if network is None:
        return False
    try:
        return ipaddress.ip_address(ip.strip()) in network
    except ValueError:
        return False


def _text(ctx: FileContext, label: str) -> str:
    try:
        return ctx.content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Fichier {label} non lisible (UTF-8 attendu)") from exc


_HOSTNAME = re.compile(
    r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+\.?$"
)


def _amass_observation(
    ctx: FileContext, name: str, addresses: list[str], version: str, extra: dict
):
    return ObservationIn(
        source_tool="amass", connector_version=version, type="exposure",
        target=name, identifier=f"host/{name}"[:200],
        title=f"Nom d'hôte découvert : {name}"[:300],
        severity="info", confidence="medium",
        normalized={"hostname": name, "addresses": addresses[:20],
                    "evidence": "passive-recon", **extra},
        raw_ref=ctx.spec.path, sha256=ctx.spec.sha256.lower(),
    )  # fmt: skip


def _amass_text_record(line: str) -> tuple[str, list[str]] | None:
    """Ligne `nom adresse[,adresse]` de `amass subs -names -ip` (Amass 5). Le reste est ignoré."""
    parts = line.split()
    if not 1 <= len(parts) <= 2 or not _HOSTNAME.match(parts[0].lower()):
        return None
    addresses: list[str] = []
    if len(parts) == 2:
        for raw in parts[1].split(","):
            try:
                addresses.append(str(ipaddress.ip_address(raw)))
            except ValueError:
                return None
    return parts[0].lower().rstrip("."), addresses


def parse_amass(ctx: FileContext) -> list[ObservationIn]:
    """Amass 3 / 4 : JSON lignes (`-json`). Amass 5 : texte de `amass subs -names -ip -o`."""
    text = _text(ctx, "Amass")
    declared, network = _declared(ctx.spec.target)
    out: list[ObservationIn] = []
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("Fichier Amass vide")
    if len(lines) > MAX_EVENTS:
        raise ValueError(f"Fichier Amass trop volumineux (plus de {MAX_EVENTS} lignes)")
    recognized = 0
    if not lines[0].lstrip().startswith("{"):  # sortie texte d'Amass 5
        seen: set[str] = set()
        for line in lines:
            record = _amass_text_record(line)
            if record is None:
                continue
            recognized += 1
            name, addresses = record
            if name in seen or not _host_in_target(name, declared, network):
                continue
            seen.add(name)
            out.append(
                _amass_observation(
                    ctx, name, addresses, AMASS_TEXT_VERSION, {"format": "subs-text"}
                )
            )
        if recognized == 0:
            raise ValueError("Aucune entrée Amass reconnue (texte `amass subs -names -ip` attendu)")
        return out
    for number, line in enumerate(lines, start=1):
        try:
            doc = json.loads(line)
        except ValueError as exc:
            raise ValueError(
                f"Ligne {number} : JSON invalide (format Amass `-json` : une entrée par ligne)"
            ) from exc
        if not isinstance(doc, dict) or not isinstance(doc.get("name"), str):
            raise ValueError(f"Ligne {number} : entrée Amass inattendue (clé « name » absente)")
        recognized += 1
        name = doc["name"].strip().lower().rstrip(".")
        if not _host_in_target(name, declared, network):
            continue
        addresses = [
            a.get("ip") for a in doc.get("addresses") or [] if isinstance(a, dict) and a.get("ip")
        ]
        extra = {"domain": doc.get("domain"), "tag": doc.get("tag"),
                 "sources": [str(s) for s in (doc.get("sources") or [])][:20]}  # fmt: skip
        out.append(_amass_observation(ctx, name, addresses, AMASS_VERSION, extra))
    if recognized == 0:
        raise ValueError("Aucune entrée Amass reconnue")
    return out


def _event_code(label: object) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", str(label).upper()).strip("_")


def parse_spiderfoot(ctx: FileContext) -> list[ObservationIn]:
    try:
        doc = json.loads(_text(ctx, "SpiderFoot"))
    except ValueError as exc:
        raise ValueError(f"JSON SpiderFoot invalide : {exc}") from exc
    if isinstance(doc, dict):
        doc = doc.get("data") or doc.get("events") or []
    if not isinstance(doc, list) or not doc:
        raise ValueError("Export SpiderFoot vide ou inattendu (liste d'événements attendue)")
    if len(doc) > MAX_EVENTS:
        raise ValueError(f"Export SpiderFoot trop volumineux (plus de {MAX_EVENTS} événements)")
    declared, network = _declared(ctx.spec.target)
    out: list[ObservationIn] = []
    recognized = 0
    for event in doc:
        if not isinstance(event, dict):
            continue
        code = _event_code(event.get("type") or event.get("event_type") or "")
        data = str(event.get("data") or "").strip()
        module = str(event.get("module") or "")
        if not code or not data:
            continue
        recognized += 1
        common = {"module": module, "event": code, "evidence": "passive-recon"}
        base = {"source_tool": "spiderfoot", "connector_version": SPIDERFOOT_VERSION,
                "raw_ref": ctx.spec.path, "sha256": ctx.spec.sha256.lower()}  # fmt: skip
        if code in ("INTERNET_NAME", "INTERNET_NAME_UNRESOLVED", "DOMAIN_NAME"):
            name = data.lower().rstrip(".")
            if _host_in_target(name, declared, network):
                out.append(
                    ObservationIn(
                        type="exposure",
                        target=name,
                        identifier=f"host/{name}"[:200],
                        title=f"Nom d'hôte découvert : {name}"[:300],
                        severity="info",
                        confidence="medium",
                        normalized={"hostname": name, **common},
                        **base,
                    )
                )
        elif code in ("TCP_PORT_OPEN", "OPEN_TCP_PORT", "UDP_PORT_OPEN", "OPEN_UDP_PORT"):
            host, _, port_text = data.rpartition(":")
            proto = "udp" if "UDP" in code else "tcp"
            if (
                port_text.isdigit()
                and 1 <= int(port_text) <= 65535
                and _ip_in_target(host, network)
            ):
                port = int(port_text)
                out.append(
                    ObservationIn(
                        type="exposure",
                        target=host,
                        port=port,
                        identifier=f"{proto}/{port}",
                        title=f"Port {port}/{proto} ouvert (découverte passive)",
                        severity="info",
                        confidence="medium",
                        normalized={"protocol": proto, **common},
                        **base,
                    )
                )
        elif code.startswith("VULNERABILITY_CVE_"):
            level = _CVE_SEVERITY.get(code.rsplit("_", 1)[-1])
            cve = re.search(r"CVE-\d{4}-\d{4,7}", data, re.IGNORECASE)
            host = str(event.get("source") or "").strip().lower().rstrip(".")
            if level and cve and _host_in_target(host, declared, network):
                out.append(
                    ObservationIn(
                        type="vulnerability",
                        target=host,
                        identifier=cve.group(0).upper(),
                        title=data.splitlines()[0][:300],
                        severity=level,
                        confidence="low",
                        normalized={"cve": cve.group(0).upper(), **common},
                        **base,
                    )
                )
    if recognized == 0:
        raise ValueError("Aucun événement SpiderFoot reconnu")
    return out
