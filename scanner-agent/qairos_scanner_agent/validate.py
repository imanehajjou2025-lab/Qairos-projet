"""Validation stricte d'un job reçu : l'agent ne fait jamais confiance au Core pour la sécurité locale.
Outil (liste blanche locale), paramètres (schéma), cible (CIDR autorisés localement ET périmètre du job)."""

import ipaddress
import re
from typing import Any

HOST_RE = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))*$")
PORTS_RE = re.compile(r"^[0-9]{1,5}([,-][0-9]{1,5}){0,40}$")
PROFILE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,200}$")
DS_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}\.xml$")


class Refused(Exception):
    """Job refusé par l'agent (jamais exécuté)."""


def _schema(tool: str, params: dict[str, Any]) -> dict[str, Any]:
    allowed: dict[str, Any] = {
        "nmap_scan": {"profile": {"discovery", "services", "top-ports"}, "ports": PORTS_RE},
        "openvas_scan": {"config": {"full-and-fast"}},
        "lynis_audit": {},
        "openscap_scan": {"profile": PROFILE_RE, "datastream": DS_RE},
    }[tool]
    extra = set(params) - set(allowed)
    if extra:
        raise Refused(f"paramètres inconnus : {sorted(extra)}")
    out = {}
    for key, rule in allowed.items():
        if key not in params:
            if tool == "openscap_scan":
                raise Refused(f"paramètre obligatoire absent : {key}")
            continue
        val = params[key]
        ok = isinstance(val, str) and ((val in rule) if isinstance(rule, set) else bool(rule.match(val)))
        if not ok:
            raise Refused(f"valeur refusée pour {key}")
        out[key] = val
    return out


def _in_networks(nets, addr) -> bool:
    return any(addr.version == n.version and addr in n for n in nets)


def validate_target(target: str, nets, scope: dict[str, Any]) -> str:
    """Retourne la cible normalisée. Les noms d'hôte sont refusés par l'agent (résolution = contournement
    possible) : seules les IP et réseaux CIDR couverts par les verrous locaux et par le périmètre du job."""
    if not isinstance(target, str) or target.startswith("-") or any(c.isspace() for c in target):
        raise Refused("cible invalide")
    try:
        net = ipaddress.ip_network(target, strict=False)
    except ValueError:
        raise Refused("cible : adresse IP ou réseau CIDR attendu") from None
    if net.num_addresses > 65536:
        raise Refused("réseau trop large")
    if not all(_in_networks(nets, a) for a in (net.network_address, net.broadcast_address)):
        raise Refused("cible hors des réseaux autorisés localement (allowed_targets)")
    job_nets = []
    for e in scope.get("targets", []):
        try:
            job_nets.append(ipaddress.ip_network(e, strict=False))
        except ValueError:
            continue  # entrée de périmètre non IP (nom d'hôte) : ignorée
    if not any(net.version == n.version and net.subnet_of(n) for n in job_nets):
        raise Refused("cible hors du périmètre transmis avec le job")
    for e in scope.get("exclusions", []):
        try:
            if ipaddress.ip_network(e, strict=False).overlaps(net):
                raise Refused(f"cible recoupe l'exclusion {e}")
        except ValueError:
            continue
    return str(net.network_address) if net.num_addresses == 1 else str(net)


def validate_job(job: dict[str, Any], enabled: list[str], nets) -> tuple[str, str, dict[str, Any]]:
    tool = job.get("tool")
    if tool not in enabled:
        raise Refused(f"outil non activé sur cet agent : {tool}")
    params = _schema(tool, job.get("params") or {})
    target = validate_target(job.get("target"), nets, job.get("scope") or {})
    return tool, target, params
