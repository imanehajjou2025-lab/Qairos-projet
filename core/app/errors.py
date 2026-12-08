"""Erreurs HTTP aux libellés français, et gestionnaires associés."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.services.ledger_signer import SignerUnavailableError


def not_found() -> HTTPException:
    # Même réponse qu'un objet inexistant : on ne révèle pas l'existence hors organisation.
    return HTTPException(status.HTTP_404_NOT_FOUND, "Ressource introuvable")


def forbidden() -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, "Action non autorisée pour votre rôle")


def unauthorized(detail: str = "Authentification requise") -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


def conflict(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail)


def bad_request(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail)


def unprocessable(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


_FRENCH = {
    "missing": "champ obligatoire",
    "int_parsing": "nombre entier attendu",
    "int_type": "nombre entier attendu",
    "bool_parsing": "booléen attendu (oui / non)",
    "bool_type": "booléen attendu (oui / non)",
    "uuid_parsing": "identifiant (UUID) invalide",
    "string_too_short": "valeur trop courte",
    "string_too_long": "valeur trop longue",
    "string_pattern_mismatch": "format invalide",
    "string_type": "texte attendu",
    "value_error.email": "adresse email invalide",
    "json_invalid": "JSON invalide",
    "extra_forbidden": "champ non autorisé",
}


def french_message(err: Any) -> str:
    """Traduit un message d'erreur Pydantic en français."""
    kind = err.get("type", "")
    ctx = err.get("ctx") or {}
    if kind == "enum":
        return f"valeur non autorisée (attendu : {ctx.get('expected', '')})"
    if kind in ("greater_than_equal", "less_than_equal"):
        sign = "≥" if kind == "greater_than_equal" else "≤"
        return f"doit être {sign} {ctx.get('ge', ctx.get('le'))}"
    if kind == "value_error":
        msg = str(err.get("msg", ""))
        return msg.removeprefix("Value error, ")
    if kind in _FRENCH:
        return _FRENCH[kind]
    if "email" in str(err.get("msg", "")).lower():
        return "adresse email invalide"
    return str(err.get("msg", "valeur invalide"))


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors: list[dict[str, Any]] = [
            {"champ": ".".join(str(p) for p in err.get("loc", ())), "message": french_message(err)}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=jsonable_encoder({"detail": "Données invalides", "erreurs": errors}),
        )

    @app.exception_handler(SignerUnavailableError)
    async def _signer(_: Request, exc: SignerUnavailableError) -> JSONResponse:
        # Clé du registre inutilisable (passphrase absente ou erronée, fichier altéré, moteur
        # interdit) : on refuse de signer avec un message exploitable, jamais un 500 opaque.
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            content={"detail": str(exc)})
