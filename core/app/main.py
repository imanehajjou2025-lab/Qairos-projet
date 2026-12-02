from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import api_router, health
from app.config import get_settings
from app.errors import install_error_handlers


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="QAIROS core",
        version=__version__,
        description="Socle GRC, module Q-CLOCK et registre de preuves ML-DSA.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    # /health à la racine pour les sondes Docker, et sous /api/v1 pour les clients.
    app.include_router(health.router)
    app.include_router(api_router)
    return app


app = create_app()
