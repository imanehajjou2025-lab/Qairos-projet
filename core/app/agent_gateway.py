# ruff: noqa: E501
"""Passerelle réseau pour les agents scanners : n'expose QUE `/api/v1/agent/*` et `/health`.

`uvicorn app.agent_gateway:app --ssl-keyfile … --ssl-certfile …` : c'est le seul port publié vers le
réseau local de Kali (mode pont) ; le reste de l'API (utilisateurs, risques, registre…) n'y est pas routé."""

from fastapi import APIRouter, FastAPI

from app import __version__
from app.api import agent, health
from app.errors import install_error_handlers


def create_gateway() -> FastAPI:
    app = FastAPI(title="QAIROS agent gateway", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    install_error_handlers(app)
    app.include_router(health.router)
    api = APIRouter(prefix="/api/v1")
    api.include_router(agent.router)
    app.include_router(api)
    return app


app = create_gateway()
