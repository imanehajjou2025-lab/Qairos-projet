"""Lancement autonome du service IA simulé : `AI_MOCK_MODE=ok uvicorn ai.mock.app:app --port 8001`."""

import os

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from ai.mock.logic import respond

app = FastAPI(title="QAIROS AI mock")
MODE = os.environ.get("AI_MOCK_MODE", "ok")
TOKEN = os.environ.get("AI_SERVICE_TOKEN") or None


@app.get("/health")
def health() -> dict[str, object]:
    return {"ok": True, "model": "mock-1", "ollama_reachable": False}


@app.post("/v1/{task}")
async def task(task: str, request: Request, authorization: str | None = Header(default=None)):
    status, body = respond(f"/v1/{task}", await request.json(), authorization, MODE, TOKEN)
    return JSONResponse(body, status_code=status)
