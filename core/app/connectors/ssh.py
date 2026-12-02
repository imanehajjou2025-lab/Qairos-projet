"""Connecteur SSH : `ssh-audit -j` exécuté sans shell, arguments validés."""

import json
import re
import shutil
import subprocess  # noqa: S404 - usage contrôlé : commande fixe, pas de shell
from typing import Any

from app.connectors import ScanError
from app.services.scope import normalize_host

ANSI_COLORS = re.compile(r"\x1b\[[0-9;]*m")


def scan_ssh(host: str, port: int, timeout: int = 10) -> dict[str, Any]:
    host = normalize_host(host)  # IP ou nom d'hôte strict : pas d'option ni de caractère spécial
    if not 1 <= port <= 65535:
        raise ScanError("port invalide")
    binary = shutil.which("ssh-audit")
    if binary is None:
        raise ScanError("ssh-audit n'est pas installé (image core sans extra « scanners »)")
    command = [binary, "-j", "-p", str(port), "-t", str(timeout), "--", host]
    try:
        completed = subprocess.run(  # noqa: S603 - liste d'arguments fixe, shell=False
            command,
            capture_output=True,
            text=True,
            timeout=timeout + 5,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        raise ScanError(f"SSH {host}:{port} : délai dépassé") from None
    # ssh-audit renvoie un code non nul dès qu'il trouve une faiblesse : on lit le JSON.
    try:
        data = json.loads(completed.stdout)
    except json.JSONDecodeError:
        text = ANSI_COLORS.sub("", completed.stdout or completed.stderr or "")
        last = text.strip().splitlines()[-1:]
        raise ScanError(
            f"SSH {host}:{port} injoignable ({' '.join(last) or 'sans réponse'})"
        ) from None
    if not isinstance(data, dict) or "kex" not in data:
        raise ScanError(f"SSH {host}:{port} : réponse ssh-audit inattendue")
    return data
