"""Contrat des quotas : mêmes règles en mémoire et dans Valkey ; cohérence entre instances (Valkey)."""

import asyncio
import uuid

import pytest
from redis import asyncio as aioredis

from qairos_ai.errors import AiError
from qairos_ai.providers.mock import MockProvider
from qairos_ai.quota import Limits, MemoryQuotaStore, ValkeyQuotaStore
from tests.conftest import VALKEY_URL, make_bundle, make_settings, never_disconnected

pytestmark = pytest.mark.anyio
LIM = Limits(requests_hour_user=3, requests_hour_org=5, tokens_day_user=100, tokens_day_org=150)


async def _valkey_ok() -> bool:
    r = aioredis.from_url(VALKEY_URL)
    try:
        return bool(await r.ping())
    except Exception:
        return False
    finally:
        await r.aclose()


@pytest.fixture(params=["memory", "valkey"])
async def store(request):
    if request.param == "memory":
        yield MemoryQuotaStore()
        return
    if not await _valkey_ok():
        pytest.skip("Valkey injoignable")
    s = ValkeyQuotaStore(VALKEY_URL, prefix=f"qtest:{uuid.uuid4().hex}")
    yield s
    r = aioredis.from_url(VALKEY_URL)
    async for k in r.scan_iter(f"{s._p}:*"):
        await r.delete(k)
    await r.aclose()
    await s.aclose()


async def test_user_limit_org_isolation(store):
    o1, o2, u = "org-1", "org-2", "user-1"
    for _ in range(3):
        assert await store.admit(o1, u, LIM) is None
    d = await store.admit(o1, u, LIM)
    assert d and d.scope == "requests_user" and 0 < d.retry_after <= 3600
    assert (
        await store.admit(o2, u, LIM) is None
    )  # même identifiant d'utilisateur, autre organisation


async def test_org_limit_shared_by_users(store):
    for i in range(5):
        assert await store.admit("o", f"u{i}", Limits(3, 5, 100, 100)) is None
    d = await store.admit("o", "u9", Limits(3, 5, 100, 100))
    assert d and d.scope == "requests_org"


async def test_token_budget_user_and_org(store):
    await store.add_tokens("o", "u", 100)
    d = await store.admit("o", "u", LIM)
    assert d and d.scope == "tokens_user" and d.retry_after > 0
    await store.add_tokens("o", "v", 60)  # l'org atteint 160 ≥ 150
    d = await store.admit("o", "w", LIM)
    assert d and d.scope == "tokens_org"
    assert await store.admit("autre", "u", LIM) is None


async def test_denied_request_does_not_consume_quota(store):
    for _ in range(3):
        await store.admit("o", "u", LIM)
    for _ in range(4):
        assert await store.admit("o", "u", LIM) is not None
    assert (await store.usage("o", "u")).requests_hour_user == 3


async def test_slots_are_exclusive_and_released(store):
    assert await store.acquire_slot("a", 1, 60)
    assert not await store.acquire_slot("b", 1, 60)
    await store.release_slot("a")
    assert await store.acquire_slot("b", 1, 60)
    assert (await store.usage("o", "u")).active_slots == 1


async def test_slot_lease_expires_if_instance_dies(store):
    assert await store.acquire_slot("dead", 1, 1)
    await asyncio.sleep(1.3)  # l'instance a disparu sans libérer : le bail expire
    assert await store.acquire_slot("alive", 1, 60)


# ---- spécifique Valkey : cohérence entre instances, atomicité, échec fermé -----------------------
@pytest.mark.valkey
async def test_two_instances_share_counters_and_slots():
    if not await _valkey_ok():
        pytest.skip("Valkey injoignable")
    prefix = f"qtest:{uuid.uuid4().hex}"
    a, b = (
        ValkeyQuotaStore(VALKEY_URL, prefix),
        ValkeyQuotaStore(VALKEY_URL, prefix),
    )  # 2 connexions
    try:
        assert await a.admit("o", "u", LIM) is None and await b.admit("o", "u", LIM) is None
        assert await a.admit("o", "u", LIM) is None
        assert (await b.admit("o", "u", LIM)).scope == "requests_user"  # a + b = 3 appels cumulés
        assert await a.acquire_slot("x", 1, 60) and not await b.acquire_slot("y", 1, 60)
        await a.add_tokens("o", "u", 10)
        assert (await b.usage("o", "u")).tokens_day_user == 10
    finally:
        r = aioredis.from_url(VALKEY_URL)
        async for k in r.scan_iter(f"{prefix}:*"):
            await r.delete(k)
        await r.aclose()
        await a.aclose()
        await b.aclose()


@pytest.mark.valkey
async def test_admission_is_atomic_under_concurrency():
    if not await _valkey_ok():
        pytest.skip("Valkey injoignable")
    prefix = f"qtest:{uuid.uuid4().hex}"
    stores = [ValkeyQuotaStore(VALKEY_URL, prefix) for _ in range(4)]
    lim = Limits(10, 1000, 10**9, 10**9)
    try:
        res = await asyncio.gather(*(stores[i % 4].admit("o", "u", lim) for i in range(80)))
        assert (
            sum(1 for r in res if r is None) == 10
        )  # exactement la limite, malgré 80 appels concurrents
        slots = await asyncio.gather(
            *(stores[i % 4].acquire_slot(f"l{i}", 2, 60) for i in range(40))
        )
        assert sum(slots) == 2
    finally:
        r = aioredis.from_url(VALKEY_URL)
        async for k in r.scan_iter(f"{prefix}:*"):
            await r.delete(k)
        await r.aclose()
        for s in stores:
            await s.aclose()


@pytest.mark.valkey
async def test_valkey_down_fails_closed_without_calling_the_model():
    dead = ValkeyQuotaStore("redis://127.0.0.1:1/0", prefix="qtest:dead")
    from qairos_ai.pipeline import Pipeline

    prov = MockProvider()
    p = Pipeline(make_settings(), prov, dead)
    with pytest.raises(AiError) as e:
        await p.run_to_result("analyze", make_bundle(), never_disconnected)
    assert (e.value.status, e.value.code) == (503, "quota_unavailable")
    assert prov.calls == []  # aucune génération sans compteur partagé
    assert not await dead.ping()
    await dead.aclose()


@pytest.mark.valkey
async def test_pipeline_two_instances_share_quota_through_valkey():
    if not await _valkey_ok():
        pytest.skip("Valkey injoignable")
    prefix = f"qtest:{uuid.uuid4().hex}"
    from qairos_ai.pipeline import Pipeline

    s1, s2 = ValkeyQuotaStore(VALKEY_URL, prefix), ValkeyQuotaStore(VALKEY_URL, prefix)
    kw = {"ai_quota_requests_per_hour_user": 3}
    p1 = Pipeline(make_settings(**kw), MockProvider(), s1)
    p2 = Pipeline(make_settings(**kw), MockProvider(), s2)
    org, user = str(uuid.uuid4()), str(uuid.uuid4())
    try:
        await p1.run_to_result("analyze", make_bundle(org, user), never_disconnected)
        await p2.run_to_result("analyze", make_bundle(org, user), never_disconnected)
        await p1.run_to_result("analyze", make_bundle(org, user), never_disconnected)
        with pytest.raises(AiError) as e:  # 4e appel, sur l'autre instance : refusé
            await p2.run_to_result("analyze", make_bundle(org, user), never_disconnected)
        assert e.value.code == "quota_exceeded"
        await p2.run_to_result("analyze", make_bundle(org, str(uuid.uuid4())), never_disconnected)
    finally:
        r = aioredis.from_url(VALKEY_URL)
        async for k in r.scan_iter(f"{prefix}:*"):
            await r.delete(k)
        await r.aclose()
        await s1.aclose()
        await s2.aclose()
