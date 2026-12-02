from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__, db

router = APIRouter(tags=["santé"])


class HealthChecks(BaseModel):
    database: Literal["ok", "indisponible"]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str = "qairos-core"
    version: str = __version__
    checks: HealthChecks


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Vivacité du service ; signale une base indisponible sans échouer."""
    db_ok = db.check_database()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        checks=HealthChecks(database="ok" if db_ok else "indisponible"),
    )
