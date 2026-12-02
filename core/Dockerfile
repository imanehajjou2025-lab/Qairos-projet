# qairos-core — image de l'API et du worker Celery.
# Base Debian 13 (trixie) : OpenSSL 3.5, nécessaire pour que sslyze 7 détecte ML-KEM (P5).
# La bibliothèque C liboqs (ML-DSA-65) sera compilée ici à l'étape P10.
FROM python:3.11-slim-trixie AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN groupadd --system qairos && useradd --system --gid qairos --home /app qairos

WORKDIR /app
COPY pyproject.toml ./
COPY app ./app
RUN pip install --upgrade pip && pip install ".[scanners]"

COPY alembic.ini ./
COPY alembic ./alembic

RUN mkdir -p /data/evidence /data/ledger && chown -R qairos:qairos /data
USER qairos

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
