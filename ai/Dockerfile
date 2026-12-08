# qairos-ai — service IA (FastAPI) ; aucun modèle dans l'image : il parle à Ollama (hôte ou autre conteneur).
FROM python:3.11-slim-trixie AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN groupadd --system qairos && useradd --system --gid qairos --home /app qairos

WORKDIR /app
COPY pyproject.toml ./
COPY qairos_ai ./qairos_ai
RUN pip install --upgrade pip && pip install .

USER qairos
EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=4).status==200 else 1)"

CMD ["uvicorn", "qairos_ai.app:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8001"]
