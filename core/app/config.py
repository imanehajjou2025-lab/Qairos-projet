"""Configuration lue uniquement depuis les variables d'environnement (ou un fichier .env)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["dev", "test", "prod"] = "dev"
    database_url: str = "postgresql+psycopg://qairos:qairos@localhost:5432/qairos"
    db_schema: str = "core"
    valkey_url: str = "redis://localhost:6379/0"
    celery_visibility_timeout_seconds: int = Field(default=300, ge=10, le=3600)
    celery_eager: bool = False  # True dans les tests : tâches exécutées sans worker

    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_expires_minutes: int = 60

    core_url: str = "http://localhost:8000"
    ai_url: str = "http://localhost:8001"
    # Le Core fonctionne sans l'IA : désactivée par défaut, activée explicitement par l'exploitant.
    ai_enabled: bool = False
    ai_service_token: str = ""  # jeton Bearer fourni au service IA (variable AI_SERVICE_TOKEN)
    # Doit dépasser le délai du service IA (AI_REQUEST_TIMEOUT_SECONDS 840 s + file d'attente 20 s) : sur CPU,
    # une sortie de 1 536 jetons (plan de migration, énumération) dépassait 540 s.
    ai_timeout_seconds: int = Field(default=900, ge=1, le=900)
    # Flux IA : le service envoie un battement toutes les 10 s ; silence max avant abandon.
    ai_stream_read_seconds: int = Field(default=60, ge=5, le=600)
    ai_max_context_bytes: int = Field(default=200_000, ge=1000, le=5_000_000)
    ollama_url: str = "http://localhost:11434"
    # Base de connaissances (RAG) : sous ces seuils de pertinence, le Core s'ABSTIENT de répondre.
    # Recalibré le 2026-12-23 sur le corpus réel (2 520 passages) : questions du corpus ≥ 0,57,
    # questions hors corpus ≤ 0,49 (banc `scripts/ai_quality.py`). À REMESURER si le corpus change
    # beaucoup : 0,40 convenait à un corpus presque vide et laissait passer 58 % des hors-sujet.
    kb_min_cosine: float = Field(
        default=0.53, ge=0, le=1
    )  # similarité cosinus minimale du meilleur passage
    kb_min_lexical: float = Field(
        default=0.08, ge=0, le=10
    )  # rang lexical (ts_rank_cd) minimal, secours
    kb_top_k: int = Field(default=5, ge=1, le=20)
    kb_excerpt_chars: int = Field(default=1000, ge=200, le=4000)  # extrait max. transmis au modèle
    kb_max_upload_mb: int = Field(default=10, ge=1, le=100)
    kb_max_chunks_per_document: int = Field(default=600, ge=1, le=5000)
    kb_embed_batch: int = Field(default=16, ge=1, le=32)

    evidence_dir: Path = Path("./data/evidence")
    max_upload_mb: int = Field(default=50, ge=1, le=500)
    max_package_mb: int = Field(default=200, ge=1, le=2000)
    # Agent scanner (Kali) : bail d'un job, taille max d'un rapport, tolérance d'horloge anti-rejeu
    scan_lease_seconds: int = Field(default=900, ge=30, le=86400)
    scan_report_max_mb: int = Field(default=50, ge=1, le=500)
    scan_clock_skew_seconds: int = Field(default=120, ge=5, le=900)
    scan_max_attempts: int = Field(default=3, ge=1, le=10)
    ledger_key_path: Path = Path("./data/ledger/ml-dsa-65.key")
    # Chiffre les graines du registre au repos (obligatoire en production) ; fournie hors du volume.
    ledger_key_passphrase: SecretStr | None = None
    # Alerte « rotation due » sur la clé active (voir GET /ledger/keys).
    # Ancrage externe du registre (opt-in) : puits « git » et/ou « tsa »
    anchor_sinks: str = ""  # liste séparée par des virgules : « git », « tsa », « ots »
    anchor_git_remote: str = ""  # dépôt distant en ajout seul (URL ou chemin), push-only
    anchor_git_dir: Path = Path("./data/anchor-git")  # copie de travail locale
    anchor_git_branch: str = "main"
    anchor_tsa_url: str = ""  # autorité d'horodatage RFC 3161
    anchor_tsa_ca_file: str = ""  # PEM des autorités de confiance : active la validation CMS réelle
    anchor_tsa_untrusted_file: str = ""  # certificats intermédiaires / TSA (PEM), facultatif
    # OpenTimestamps (Bitcoin) : calendriers publics (virgules) ; un seul suffit
    anchor_ots_calendars: str = (
        "https://alice.btc.calendar.opentimestamps.org,https://bob.btc.calendar.opentimestamps.org"
    )
    anchor_tsa_timeout_seconds: int = Field(default=15, ge=1, le=120)
    anchor_heartbeat_hours: int = Field(default=24, ge=1, le=168)
    anchor_heartbeat_max_age_hours: int = Field(default=48, ge=1, le=720)
    anchor_max_attempts: int = Field(default=50, ge=1, le=1000)
    ledger_key_rotation_days: int = Field(default=365, ge=1, le=3650)

    cors_origins: list[str] = ["http://localhost:5173"]

    @field_validator("jwt_secret")
    @classmethod
    def _reject_placeholder(cls, value: str) -> str:
        if value.startswith("change-me"):
            raise ValueError("JWT_SECRET doit être remplacé par une valeur aléatoire")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # valeurs fournies par l'environnement
