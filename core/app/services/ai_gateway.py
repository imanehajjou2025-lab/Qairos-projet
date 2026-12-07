"""Passerelle vers le service IA : unique point d'appel, délai maximal, erreurs normalisées.

Le Core fonctionne sans l'IA : toute indisponibilité devient une `AiUnavailableError` que l'API
traduit en erreur claire limitée aux routes IA ; aucun autre module n'en dépend.
"""

from typing import Any

import httpx

from app.config import get_settings

_OUTPUT_ERRORS = {"invalid_output", "output_truncated", "context_overflow"}
_transport: httpx.BaseTransport | None = None  # injectable (tests, mock en processus)


class AiUnavailableError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


class AiProtocolError(Exception):
    """Réponse reçue mais inexploitable (JSON invalide, erreur applicative du service)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def set_transport(transport: httpx.BaseTransport | None) -> None:
    global _transport  # noqa: PLW0603
    _transport = transport


def _client() -> httpx.Client:
    s = get_settings()
    headers = {"Authorization": f"Bearer {s.ai_service_token}"} if s.ai_service_token else {}
    return httpx.Client(
        base_url=s.ai_url, timeout=s.ai_timeout_seconds, headers=headers, transport=_transport
    )


def enabled() -> bool:
    return get_settings().ai_enabled


def call(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not enabled():
        raise AiUnavailableError(
            "disabled", "Le service IA est désactivé (AI_ENABLED). Le reste de QAIROS fonctionne."
        )
    try:
        with _client() as client:
            response = client.post(path, json=payload)
    except httpx.TimeoutException as exc:
        raise AiUnavailableError("timeout", "Le service IA n'a pas répondu à temps.") from exc
    except httpx.HTTPError as exc:
        raise AiUnavailableError("unreachable", "Le service IA est injoignable.") from exc
    if response.status_code >= 400:
        try:
            err = response.json().get("error", {})
            code, message = str(err.get("code", "internal_error")), str(err.get("message", ""))
        except (ValueError, AttributeError):
            code, message = "internal_error", ""
        # Sortie inexploitable (tronquée, invalide, fenêtre saturée) : erreur de protocole.
        # Service surchargé (`busy`) ou injoignable : « indisponible ».
        if code not in _OUTPUT_ERRORS and (
            code in ("model_unavailable", "timeout", "busy", "quota_unavailable")
            or response.status_code in (502, 503, 504)
        ):
            raise AiUnavailableError(code, message or "Le modèle local n'est pas joignable.")
        raise AiProtocolError(
            code, message or f"Erreur du service IA (HTTP {response.status_code})"
        )
    try:
        body = response.json()
    except ValueError as exc:
        raise AiProtocolError("invalid_response", "Réponse du service IA non JSON.") from exc
    if not isinstance(body, dict):
        raise AiProtocolError("invalid_response", "Réponse du service IA inattendue.")
    return body


def health() -> dict[str, Any]:
    """État du service pour l'interface ; ne lève jamais d'exception."""
    if not enabled():
        return {"enabled": False, "reachable": False, "detail": "désactivé"}
    try:
        with _client() as client:
            response = client.get("/health", timeout=3)
        data = response.json() if response.status_code == 200 else {}
        return {"enabled": True, "reachable": response.status_code == 200, **{
            k: data.get(k) for k in ("model", "ollama_reachable")}}  # fmt: skip
    except (httpx.HTTPError, ValueError):
        return {"enabled": True, "reachable": False, "detail": "injoignable"}
