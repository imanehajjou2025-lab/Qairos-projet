"""Configuration du service IA : variables d'environnement uniquement (aucun secret en dur)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    environment: Literal["dev", "test", "prod"] = "dev"
    # Authentification du Core (jeton partagé, comme AI_SERVICE_TOKEN côté Core).
    ai_service_token: str = ""

    # Fournisseur de langage : interchangeable sans toucher aux assistants.
    ai_provider: Literal["ollama", "mock"] = "ollama"
    ai_model: str = "qwen2.5:7b"
    ollama_url: str = "http://localhost:11434"
    ai_keep_alive: str = "10m"
    ai_think: Literal["unset", "true", "false"] = "unset"  # Qwen3 : "false" coupe le raisonnement
    ai_mock_mode: str = "ok"  # voir providers/mock.py

    # Embeddings (recherche dans la base de connaissances) : modèle multilingue, 1024 dimensions.
    ai_embed_model: str = "bge-m3"
    ai_embed_dim: int = Field(default=1024, ge=8, le=4096)
    ai_embed_max_texts: int = Field(default=32, ge=1, le=256)
    ai_embed_max_chars: int = Field(default=6000, ge=100, le=50000)
    ai_embed_keep_alive: str = "30s"  # libère vite la RAM : le modèle de génération reste prioritaire
    ai_embed_timeout_seconds: int = Field(default=120, ge=5, le=900)

    # Génération.
    # 6144 depuis 4F : avec 4096, les passages de vrais PDF (1 000 à 2 600 caractères) étaient TOUS retirés du
    # contexte et le modèle répondait « non mentionné » sans rien lire.
    ai_num_ctx: int = Field(default=6144, ge=512, le=32768)
    ai_max_output_tokens: int = Field(default=1024, ge=16, le=8192)
    # La base de connaissances seule reçoit un contexte et une sortie plus grands (passages de PDF, énumérations de
    # 12 paramètres SLH-DSA). Les appliquer à toutes les tâches faisait dépasser le délai au plan de migration (5B).
    ai_knowledge_max_output_tokens: int = Field(default=1536, ge=16, le=8192)
    ai_knowledge_max_prompt_tokens: int = Field(default=3500, ge=256, le=32768)
    ai_temperature: float = Field(default=0.1, ge=0, le=2)
    ai_seed: int = 42
    ai_max_prompt_tokens: int = Field(default=2000, ge=256, le=32768)  # coût CPU du préremplissage
    ai_num_thread: int | None = Field(default=None, ge=1, le=64)  # None = réglage d'Ollama
    ai_max_attempts: int = Field(default=2, ge=1, le=3)

    # Délais (secondes). Le Core doit attendre plus longtemps que `ai_request_timeout_seconds`.
    ai_request_timeout_seconds: int = Field(default=840, ge=5, le=1800)
    ai_stream_idle_timeout_seconds: int = Field(default=90, ge=1, le=600)  # entre deux jetons
    ai_first_token_timeout_seconds: int = Field(
        default=420, ge=1, le=1800
    )  # préremplissage CPU compris
    ai_queue_wait_seconds: int = Field(default=20, ge=0, le=300)

    # Garde-fous d'entrée.
    ai_max_bundle_bytes: int = Field(default=200_000, ge=1000, le=5_000_000)
    ai_max_question_chars: int = Field(default=2000, ge=10, le=20000)
    ai_max_string_chars: int = Field(default=2000, ge=50, le=20000)

    # Consommation : partagée entre instances (Valkey) ; `memory` = une seule instance, jamais en prod.
    ai_quota_backend: Literal["valkey", "memory"] = "valkey"
    valkey_url: str = "redis://localhost:6379/0"
    ai_quota_prefix: str = "qairos:ai"
    ai_max_concurrent_generations: int = Field(default=1, ge=1, le=16)
    ai_quota_requests_per_hour_user: int = Field(default=30, ge=1)
    ai_quota_requests_per_hour_org: int = Field(default=200, ge=1)
    ai_quota_tokens_per_day_user: int = Field(default=100_000, ge=1)
    ai_quota_tokens_per_day_org: int = Field(default=500_000, ge=1)

    @model_validator(mode="after")
    def _production_rules(self) -> "Settings":
        if self.environment == "prod":
            if not self.ai_service_token:
                raise ValueError("AI_SERVICE_TOKEN est obligatoire en production")
            if self.ai_quota_backend == "memory":
                raise ValueError(
                    "Les quotas en mémoire sont interdits en production (multi-instances)"
                )
            if self.ai_provider == "mock":
                raise ValueError("Le fournisseur mock est interdit en production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
