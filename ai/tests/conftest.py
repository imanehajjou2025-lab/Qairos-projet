import os
import uuid

import pytest

from qairos_ai.config import Settings
from qairos_ai.pipeline import Pipeline
from qairos_ai.providers.mock import MockProvider
from qairos_ai.quota import MemoryQuotaStore


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def make_settings(**kw) -> Settings:
    base = dict(
        environment="test", ai_provider="mock", ai_quota_backend="memory", ai_service_token="",
        ai_request_timeout_seconds=10, ai_stream_idle_timeout_seconds=5, ai_queue_wait_seconds=1,
    )  # fmt: skip
    base.update(kw)
    return Settings(_env_file=None, **base)


def make_bundle(
    org=None, user=None, question="Pourquoi cet actif est-il critique ?", entities=None, **kw
):
    ents = entities if entities is not None else [
        {"type": "asset", "id": "a-1", "data": {"name": "WEB01", "criticality": 4}},
        {"type": "technical_finding", "id": "f-1", "data": {"cve_id": "CVE-2024-0001", "priority_score": 87}},
    ]  # fmt: skip
    return {
        "request_id": kw.pop("request_id", str(uuid.uuid4())),
        "organization_id": org or str(uuid.uuid4()), "user_id": user or str(uuid.uuid4()),
        "user_role": "rssi", "language": "fr", "task": "analyze_asset", "question": question,
        "context": {"entities": ents, "engine_results": [{"name": "criticality_score", "value": 0.82}], "documents": []},
        **kw,
    }  # fmt: skip


async def never_disconnected() -> bool:
    return False


@pytest.fixture
def pipe():
    """Pipeline avec fournisseur simulé et quotas en mémoire (fabrique : pipe(**réglages))."""

    def factory(provider=None, quota=None, **settings_kw):
        return Pipeline(
            make_settings(**settings_kw), provider or MockProvider(), quota or MemoryQuotaStore()
        )

    return factory


VALKEY_URL = os.environ.get("VALKEY_URL", "redis://localhost:6379/0").rsplit("/", 1)[0] + "/15"
