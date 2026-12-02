"""Erreurs HTTP aux libellés français, et gestionnaires associés."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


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


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors: list[dict[str, Any]] = [
            {"champ": ".".join(str(p) for p in err.get("loc", ())), "message": err.get("msg")}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=jsonable_encoder({"detail": "Données invalides", "erreurs": errors}),
        )
