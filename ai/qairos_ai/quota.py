"""Quotas de consommation et créneaux de génération, partagés entre instances.

- `ValkeyQuotaStore` : état dans Valkey, opérations **atomiques** (scripts Lua) et horloge du serveur
  Valkey (pas celle de chaque instance). Compteurs séparés par organisation ET par utilisateur
  (la clé « utilisateur » contient aussi l'organisation).
- `MemoryQuotaStore` : mêmes règles, mais local au processus ; réservé aux tests et au développement
  mono-instance (refusé en production par la configuration).
Si Valkey est indisponible, la génération est **refusée** (échec fermé) : sans compteur partagé, la
limite de consommation ne peut pas être garantie.
"""

import contextlib
import time
from dataclasses import dataclass
from typing import Protocol

from redis import asyncio as aioredis
from redis.exceptions import RedisError

from qairos_ai.config import Settings
from qairos_ai.errors import AiError


@dataclass(frozen=True)
class Limits:
    requests_hour_user: int
    requests_hour_org: int
    tokens_day_user: int
    tokens_day_org: int


@dataclass(frozen=True)
class Denied:
    scope: str  # requests_user | requests_org | tokens_user | tokens_org
    retry_after: int


@dataclass(frozen=True)
class Usage:
    requests_hour_user: int
    requests_hour_org: int
    tokens_day_user: int
    tokens_day_org: int
    active_slots: int


class QuotaStore(Protocol):
    async def admit(self, org: str, user: str, limits: Limits) -> Denied | None: ...
    async def add_tokens(self, org: str, user: str, tokens: int) -> None: ...
    async def acquire_slot(self, lease: str, max_slots: int, ttl: int) -> bool: ...
    async def release_slot(self, lease: str) -> None: ...
    async def usage(self, org: str, user: str) -> Usage: ...
    async def ping(self) -> bool: ...
    async def aclose(self) -> None: ...


_MESSAGES = {
    "requests_user": "Limite horaire de requêtes IA atteinte pour cet utilisateur.",
    "requests_org": "Limite horaire de requêtes IA atteinte pour l'organisation.",
    "tokens_user": "Budget quotidien de jetons IA épuisé pour cet utilisateur.",
    "tokens_org": "Budget quotidien de jetons IA épuisé pour l'organisation.",
}


def quota_error(denied: Denied) -> AiError:
    return AiError(
        429, "quota_exceeded", _MESSAGES[denied.scope], retry_after=max(1, denied.retry_after)
    )


# --------------------------------------------------------------------------------------------
_ADMIT = """
local t = redis.call('TIME'); local now = tonumber(t[1])
local hour = math.floor(now/3600); local day = math.floor(now/86400)
local p, org, user = ARGV[1], ARGV[2], ARGV[3]
local k_ur = p..':req:'..hour..':u:'..org..':'..user
local k_or = p..':req:'..hour..':o:'..org
local k_ut = p..':tok:'..day..':u:'..org..':'..user
local k_ot = p..':tok:'..day..':o:'..org
local function n(k) return tonumber(redis.call('GET', k) or '0') end
local hl = (hour+1)*3600 - now; local dl = (day+1)*86400 - now
if n(k_ut) >= tonumber(ARGV[6]) then return {0, 'tokens_user', dl} end
if n(k_ot) >= tonumber(ARGV[7]) then return {0, 'tokens_org', dl} end
if n(k_ur) >= tonumber(ARGV[4]) then return {0, 'requests_user', hl} end
if n(k_or) >= tonumber(ARGV[5]) then return {0, 'requests_org', hl} end
redis.call('INCR', k_ur); redis.call('EXPIRE', k_ur, hl + 60)
redis.call('INCR', k_or); redis.call('EXPIRE', k_or, hl + 60)
return {1, '', 0}
"""
_ADD_TOKENS = """
local t = redis.call('TIME'); local now = tonumber(t[1])
local day = math.floor(now/86400); local dl = (day+1)*86400 - now
local p, org, user, amount = ARGV[1], ARGV[2], ARGV[3], tonumber(ARGV[4])
for _, k in ipairs({p..':tok:'..day..':u:'..org..':'..user, p..':tok:'..day..':o:'..org}) do
  redis.call('INCRBY', k, amount); redis.call('EXPIRE', k, dl + 3600)
end
return 1
"""
_ACQUIRE = """
local t = redis.call('TIME'); local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
if redis.call('ZCARD', KEYS[1]) < tonumber(ARGV[2]) then
  redis.call('ZADD', KEYS[1], now + tonumber(ARGV[3]), ARGV[1])
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]) + 60)
  return 1
end
return 0
"""
_USAGE = """
local t = redis.call('TIME'); local now = tonumber(t[1])
local hour = math.floor(now/3600); local day = math.floor(now/86400)
local p, org, user = ARGV[1], ARGV[2], ARGV[3]
local function n(k) return tonumber(redis.call('GET', k) or '0') end
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
return {n(p..':req:'..hour..':u:'..org..':'..user), n(p..':req:'..hour..':o:'..org),
        n(p..':tok:'..day..':u:'..org..':'..user), n(p..':tok:'..day..':o:'..org),
        redis.call('ZCARD', KEYS[1])}
"""


class ValkeyQuotaStore:
    def __init__(
        self, url: str, prefix: str = "qairos:ai", client: aioredis.Redis | None = None
    ) -> None:
        self._r = client or aioredis.from_url(url, decode_responses=True)
        self._p = prefix
        self._admit = self._r.register_script(_ADMIT)
        self._add = self._r.register_script(_ADD_TOKENS)
        self._acq = self._r.register_script(_ACQUIRE)
        self._usage = self._r.register_script(_USAGE)

    @property
    def _slots(self) -> str:
        return f"{self._p}:slots"

    @staticmethod
    def _unavailable(exc: Exception) -> AiError:
        return AiError(
            503,
            "quota_unavailable",
            "Le compteur de consommation (Valkey) est indisponible : génération refusée.",
        )

    async def admit(self, org: str, user: str, limits: Limits) -> Denied | None:
        try:
            res = await self._admit(
                keys=[],
                args=[
                    self._p,
                    org,
                    user,
                    limits.requests_hour_user,
                    limits.requests_hour_org,
                    limits.tokens_day_user,
                    limits.tokens_day_org,
                ],
            )
        except RedisError as exc:
            raise self._unavailable(exc) from exc
        return None if int(res[0]) == 1 else Denied(str(res[1]), int(res[2]))

    async def add_tokens(self, org: str, user: str, tokens: int) -> None:
        if tokens <= 0:
            return
        with contextlib.suppress(
            RedisError
        ):  # génération déjà faite ; écart visible dans les journaux
            await self._add(keys=[], args=[self._p, org, user, tokens])

    async def acquire_slot(self, lease: str, max_slots: int, ttl: int) -> bool:
        try:
            return int(await self._acq(keys=[self._slots], args=[lease, max_slots, ttl])) == 1
        except RedisError as exc:
            raise self._unavailable(exc) from exc

    async def release_slot(self, lease: str) -> None:
        with contextlib.suppress(RedisError):  # le bail expire seul (TTL)
            await self._r.zrem(self._slots, lease)

    async def usage(self, org: str, user: str) -> Usage:
        try:
            r = await self._usage(keys=[self._slots], args=[self._p, org, user])
        except RedisError as exc:
            raise self._unavailable(exc) from exc
        return Usage(*(int(x) for x in r))

    async def ping(self) -> bool:
        try:
            return bool(await self._r.ping())
        except RedisError:
            return False

    async def aclose(self) -> None:
        await self._r.aclose()


class MemoryQuotaStore:
    """Local au processus : NE garantit PAS la cohérence entre instances."""

    def __init__(self) -> None:
        self._counters: dict[str, int] = {}
        self._leases: dict[str, float] = {}

    @staticmethod
    def _keys(org: str, user: str) -> tuple[str, str, str, str, int, int]:
        now = int(time.time())
        hour, day = now // 3600, now // 86400
        return (
            f"req:{hour}:u:{org}:{user}",
            f"req:{hour}:o:{org}",
            f"tok:{day}:u:{org}:{user}",
            f"tok:{day}:o:{org}",
            (hour + 1) * 3600 - now,
            (day + 1) * 86400 - now,
        )

    async def admit(self, org: str, user: str, limits: Limits) -> Denied | None:
        ur, orr, ut, ot, hl, dl = self._keys(org, user)
        c = self._counters
        if c.get(ut, 0) >= limits.tokens_day_user:
            return Denied("tokens_user", dl)
        if c.get(ot, 0) >= limits.tokens_day_org:
            return Denied("tokens_org", dl)
        if c.get(ur, 0) >= limits.requests_hour_user:
            return Denied("requests_user", hl)
        if c.get(orr, 0) >= limits.requests_hour_org:
            return Denied("requests_org", hl)
        c[ur] = c.get(ur, 0) + 1
        c[orr] = c.get(orr, 0) + 1
        return None

    async def add_tokens(self, org: str, user: str, tokens: int) -> None:
        _, _, ut, ot, _, _ = self._keys(org, user)
        for k in (ut, ot):
            self._counters[k] = self._counters.get(k, 0) + max(0, tokens)

    async def acquire_slot(self, lease: str, max_slots: int, ttl: int) -> bool:
        now = time.monotonic()
        self._leases = {k: v for k, v in self._leases.items() if v > now}
        if len(self._leases) < max_slots:
            self._leases[lease] = now + ttl
            return True
        return False

    async def release_slot(self, lease: str) -> None:
        self._leases.pop(lease, None)

    async def usage(self, org: str, user: str) -> Usage:
        ur, orr, ut, ot, _, _ = self._keys(org, user)
        c = self._counters
        now = time.monotonic()
        active = sum(1 for v in self._leases.values() if v > now)
        return Usage(c.get(ur, 0), c.get(orr, 0), c.get(ut, 0), c.get(ot, 0), active)

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None


def build_store(settings: Settings) -> QuotaStore:
    if settings.ai_quota_backend == "memory":
        return MemoryQuotaStore()
    return ValkeyQuotaStore(settings.valkey_url, settings.ai_quota_prefix)


def limits_from(settings: Settings) -> Limits:
    return Limits(
        settings.ai_quota_requests_per_hour_user,
        settings.ai_quota_requests_per_hour_org,
        settings.ai_quota_tokens_per_day_user,
        settings.ai_quota_tokens_per_day_org,
    )
