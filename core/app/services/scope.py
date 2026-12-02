"""Périmètres autorisés (principe n° 4) : validation des entrées et appartenance d'une cible.

Syntaxe d'une entrée (cibles comme exclusions) :
- adresse IP : `10.0.2.20`, `2001:db8::1`
- réseau CIDR : `10.0.2.0/24`
- domaine exact : `vpn.chu-atlas.ma`
- sous-domaines : `*.chu-atlas.ma` (tous les sous-domaines, pas le domaine lui-même)
Les exclusions l'emportent sur les cibles.
"""

import ipaddress
import re
from dataclasses import dataclass

HOST_RE = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))*$")

IpAddr = ipaddress.IPv4Address | ipaddress.IPv6Address


def normalize_host(value: str) -> str:
    """Cible normalisée : IP canonique, ou nom en minuscules sans point final."""
    value = value.strip().lower().rstrip(".")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        pass
    if not HOST_RE.match(value):
        raise ValueError(f"cible invalide : « {value} » (IP ou nom d'hôte attendu)")
    return value


def parse_ip(value: str) -> IpAddr | None:
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def normalize_entry(value: str) -> str:
    """Valide et normalise une entrée de périmètre (lève ValueError en français)."""
    raw = value.strip().lower().rstrip(".")
    if "/" in raw:
        try:
            return str(ipaddress.ip_network(raw, strict=False))
        except ValueError:
            raise ValueError(f"réseau CIDR invalide : « {value} »") from None
    if raw.startswith("*."):
        domain = raw[2:]
        if not HOST_RE.match(domain) or "." not in domain:
            raise ValueError(f"domaine invalide : « {value} »")
        return f"*.{domain}"
    if parse_ip(raw) is not None:
        return str(ipaddress.ip_address(raw))
    if not HOST_RE.match(raw):
        raise ValueError(f"entrée invalide : « {value} » (IP, CIDR, domaine ou *.domaine)")
    return raw


def _entry_matches(entry: str, host: str, ip: IpAddr | None) -> bool:
    if "/" in entry:
        return ip is not None and ip in ipaddress.ip_network(entry)
    if ip is not None:
        return parse_ip(entry) == ip
    if entry.startswith("*."):
        return host.endswith(entry[1:])  # « .domaine »
    return host == entry


@dataclass(frozen=True)
class ScopeDecision:
    allowed: bool
    reason: str


def check_target(targets: list[str], exclusions: list[str], host: str) -> ScopeDecision:
    """La cible (déjà normalisée) appartient-elle au périmètre ?"""
    ip = parse_ip(host)
    for entry in exclusions:
        if _entry_matches(entry, host, ip):
            return ScopeDecision(False, f"exclue par « {entry} »")
    for entry in targets:
        if _entry_matches(entry, host, ip):
            return ScopeDecision(True, f"incluse par « {entry} »")
    return ScopeDecision(False, "hors périmètre")
