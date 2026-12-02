"""Rattachement d'une observation aux actifs (règle 7.1).

- correspondance exacte IP, hostname ou FQDN → `confirmed` ;
- correspondance partielle → `uncertain` (file de l'analyste) :
  même /24 (IPv4) ou /64 (IPv6), sous-domaine dans un sens ou l'autre, ou nom court identique
  (`dpi01.chu-atlas.ma` ↔ hostname `dpi01`) ;
- aucune → observation non rattachée.
Dès qu'une correspondance exacte existe, les correspondances partielles sont ignorées.
"""

import ipaddress
import uuid
from dataclasses import dataclass

from app.models import Asset, MatchType
from app.services.scope import parse_ip


@dataclass(frozen=True)
class Candidate:
    asset_id: uuid.UUID
    match_type: MatchType
    reason: str


def _same_network(a: ipaddress.IPv4Address | ipaddress.IPv6Address, b: str | None) -> bool:
    other = parse_ip(b) if b else None
    if other is None or other.version != a.version:
        return False
    prefix = 24 if a.version == 4 else 64
    return other in ipaddress.ip_network(f"{a}/{prefix}", strict=False)


def _related_names(target: str, name: str) -> str | None:
    if target.endswith("." + name):
        return f"{target} est un sous-domaine de {name}"
    if name.endswith("." + target):
        return f"{name} est un sous-domaine de {target}"
    if "." not in name and target.split(".", 1)[0] == name:
        return f"nom court identique ({name})"
    return None


def find_candidates(target: str, assets: list[Asset]) -> list[Candidate]:
    """`target` est normalisé ; `assets` = actifs non archivés de l'organisation."""
    ip = parse_ip(target)
    exact: list[Candidate] = []
    partial: list[Candidate] = []
    for asset in assets:
        asset_ip = None if asset.ip is None else str(asset.ip)
        names = {n for n in (asset.hostname, asset.fqdn) if n}
        if ip is not None:
            if asset_ip is not None and parse_ip(asset_ip) == ip:
                exact.append(Candidate(asset.id, MatchType.CONFIRMED, f"IP identique ({ip})"))
            elif _same_network(ip, asset_ip):
                net = "/24" if ip.version == 4 else "/64"
                partial.append(
                    Candidate(
                        asset.id, MatchType.UNCERTAIN, f"même réseau {net} ({asset_ip} ~ {ip})"
                    )
                )
            continue
        if target in names:
            field = "FQDN" if target == asset.fqdn else "nom d'hôte"
            exact.append(Candidate(asset.id, MatchType.CONFIRMED, f"{field} identique ({target})"))
            continue
        for name in sorted(names):
            reason = _related_names(target, name)
            if reason:
                partial.append(Candidate(asset.id, MatchType.UNCERTAIN, reason))
                break
    return exact or partial
