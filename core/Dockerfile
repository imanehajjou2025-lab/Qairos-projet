# qairos-core — image de l'API et du worker Celery.
# Base Debian 13 (trixie) : OpenSSL 3.5, nécessaire pour que sslyze 7 détecte ML-KEM (P5).
# ML-DSA-65 : moteur `cryptography` (extra pqc, OpenSSL >= 3.5) ; le repli dilithium-py est exclu de l'image.
FROM python:3.11-slim-trixie AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    XDG_CACHE_HOME=/tmp/.cache

# git : puits d'ancrage externe du registre (ANCHOR_SINKS=git). `upgrade` : correctifs Debian publiés après
# l'image de base (openssl, glibc…, revue Trivy de la 5B).
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends git libpango-1.0-0 libpangoft2-1.0-0 \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system qairos && useradd --system --gid qairos --home /app qairos

WORKDIR /app
COPY pyproject.toml ./
COPY app ./app
RUN pip install --upgrade pip "setuptools>=78.1.1" "wheel>=0.46.2" "jaraco.context>=6.1" && pip install ".[scanners,pqc,reports]"

COPY alembic.ini ./
COPY alembic ./alembic

RUN mkdir -p /data/evidence /data/ledger /data/anchor /anchor-remote && chown -R qairos:qairos /data /anchor-remote
USER qairos

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
