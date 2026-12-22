"""Configuration de l'agent : fichier TOML (/etc/qairos-agent/agent.toml) ; le jeton est lu dans un
fichier séparé (0600), jamais en argument de ligne de commande ni dans les journaux."""

import ipaddress
import os
import re
import stat
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ALL_TOOLS = ("nmap_scan", "openvas_scan", "lynis_audit", "openscap_scan")


class ConfigError(Exception):
    pass


@dataclass
class Config:
    core_url: str
    token: str
    allowed_targets: list[str]  # CIDR / IP que CET agent accepte de scanner (second verrou)
    enabled_tools: list[str] = field(default_factory=lambda: list(ALL_TOOLS))
    ca_file: str | None = None  # autorité du Core (HTTPS) ; None = magasin système
    client_cert: str | None = None  # mTLS (facultatif)
    client_key: str | None = None
    work_dir: Path = Path("/var/lib/qairos-agent/work")
    poll_seconds: float = 15.0
    max_report_bytes: int = 50 * 2**20
    timeouts: dict[str, int] = field(default_factory=lambda: {
        "nmap_scan": 1800, "openvas_scan": 14400, "lynis_audit": 900, "openscap_scan": 1800})
    self_addresses: list[str] = field(default_factory=list)  # adresses de CET hôte (lynis/openscap)
    openscap_datastreams_dir: Path = Path("/usr/share/xml/scap/ssg/content")
    gvm_config: str = "/etc/qairos-agent/gvm-tools.conf"  # identifiants GVM hors ligne de commande
    gvm_socket: str = "/run/gvmd/gvmd.sock"
    # Lynis exige root : l'agent (sans privilèges, NoNewPrivileges) démarre seulement ce service systemd,
    # autorisé par une règle polkit limitée à cette unité ; il relit ensuite le rapport (fichier fixe).
    lynis_unit: str | None = None
    lynis_report: Path = Path("/var/lib/qairos-agent/lynis/lynis-report.dat")
    allow_insecure_http: bool = False  # uniquement pour les tests locaux (jamais en production)

    def networks(self) -> list:
        return [ipaddress.ip_network(t, strict=False) for t in self.allowed_targets]


def _read_token(path: str) -> str:
    p = Path(path)
    if os.name == "posix":
        mode = stat.S_IMODE(p.stat().st_mode)
        if mode & 0o077:
            raise ConfigError(f"{p} doit être en 0600 (droits actuels {oct(mode)})")
    token = p.read_text(encoding="utf-8").strip()
    if not token.startswith("qagt_"):
        raise ConfigError("Jeton d'agent invalide (préfixe qagt_ attendu)")
    return token


def load(path: str) -> Config:
    try:
        raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"Configuration illisible : {exc}") from exc
    for key in ("core_url", "token_file", "allowed_targets"):
        if key not in raw:
            raise ConfigError(f"Clé obligatoire absente : {key}")
    url = str(raw["core_url"]).rstrip("/")
    allow_http = bool(raw.get("allow_insecure_http", False))
    if not url.startswith("https://") and not (allow_http and url.startswith("http://")):
        raise ConfigError("core_url doit être en https:// (http:// seulement avec allow_insecure_http)")
    targets = [str(t) for t in raw["allowed_targets"]]
    if not targets:
        raise ConfigError("allowed_targets ne peut pas être vide")
    for t in targets:
        try:
            ipaddress.ip_network(t, strict=False)
        except ValueError as exc:
            raise ConfigError(f"allowed_targets : entrée invalide « {t} »") from exc
    tools = [str(t) for t in raw.get("enabled_tools", ALL_TOOLS)]
    bad = [t for t in tools if t not in ALL_TOOLS]
    if bad:
        raise ConfigError(f"Outils inconnus : {bad}")
    cfg = Config(core_url=url, token=_read_token(str(raw["token_file"])), allowed_targets=targets,
                 enabled_tools=tools, allow_insecure_http=allow_http)  # fmt: skip
    for attr in ("ca_file", "client_cert", "client_key", "gvm_config", "gvm_socket"):
        if attr in raw:
            setattr(cfg, attr, str(raw[attr]))
    for attr in ("work_dir", "openscap_datastreams_dir", "lynis_report"):
        if attr in raw:
            setattr(cfg, attr, Path(str(raw[attr])))
    if "lynis_unit" in raw:
        unit = str(raw["lynis_unit"])
        if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,60}\.service", unit):
            raise ConfigError(f"lynis_unit invalide : {unit}")
        cfg.lynis_unit = unit
    if "poll_seconds" in raw:
        cfg.poll_seconds = float(raw["poll_seconds"])
    if "max_report_bytes" in raw:
        cfg.max_report_bytes = int(raw["max_report_bytes"])
    cfg.timeouts.update({k: int(v) for k, v in dict(raw.get("timeouts", {})).items() if k in ALL_TOOLS})
    cfg.self_addresses = [str(a) for a in raw.get("self_addresses", [])]
    return cfg
