"""Client HTTPS du Core : jeton Bearer + horodatage + nonce aléatoire par requête (anti-rejeu)."""

import hashlib
import secrets
import time
from pathlib import Path
from typing import Any

import httpx

from qairos_scanner_agent import __version__
from qairos_scanner_agent.config import Config


class CoreError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class Core:
    def __init__(self, cfg: Config, transport: httpx.BaseTransport | None = None):
        verify: Any = cfg.ca_file or True
        cert = (cfg.client_cert, cfg.client_key) if cfg.client_cert and cfg.client_key else None
        self._c = httpx.Client(base_url=cfg.core_url + "/api/v1/agent", timeout=httpx.Timeout(30.0, read=120.0),
                               verify=verify, cert=cert, transport=transport, follow_redirects=False)  # fmt: skip
        self._token = cfg.token

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}", "X-Qairos-Timestamp": str(int(time.time())),
                "X-Qairos-Nonce": secrets.token_hex(16), "User-Agent": f"qairos-scanner-agent/{__version__}"}  # fmt: skip

    def _req(self, method: str, path: str, **kw: Any) -> httpx.Response:
        try:
            r = self._c.request(method, path, headers=self._headers(), **kw)
        except httpx.HTTPError as exc:
            raise CoreError(f"Core injoignable : {type(exc).__name__}") from exc
        if r.status_code in (401, 403):
            raise CoreError("authentification refusée (jeton révoqué ou horloge décalée ?)", r.status_code)
        if r.status_code >= 400:
            raise CoreError(f"Core : HTTP {r.status_code} {r.text[:150]}", r.status_code)
        return r

    def hello(self, hostname: str) -> dict:
        return self._req("POST", "/hello", json={"version": __version__, "hostname": hostname[:200]}).json()

    def claim(self) -> dict | None:
        r = self._req("POST", "/claim")
        return None if r.status_code == 204 else r.json()

    def heartbeat(self, job_id: str) -> bool:
        return bool(self._req("POST", f"/jobs/{job_id}/heartbeat").json().get("continue"))

    def fail(self, job_id: str, error: str, retryable: bool) -> None:
        self._req("POST", f"/jobs/{job_id}/fail", json={"error": error[:900], "retryable": retryable})

    def report(self, job_id: str, path: Path, tool_version: str) -> dict:
        data = path.read_bytes()
        files = {"file": (path.name, data)}
        form = {"sha256": hashlib.sha256(data).hexdigest(), "tool_version": tool_version[:100]}
        return self._req("POST", f"/jobs/{job_id}/report", files=files, data=form).json()
