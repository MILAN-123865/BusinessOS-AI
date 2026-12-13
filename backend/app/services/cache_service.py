"""
Distributed Cache, Rate Limiting & Token Revocation Service.

Uses async Redis when reachable and transparently degrades to a bounded
in-memory TTL store when Redis is unavailable in local development or tests.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, Optional, Tuple

import redis.asyncio as aioredis

from app.config.settings import settings

logger = logging.getLogger(__name__)


class CacheAndSecurityStore:
    """Unified async store for caching, sliding-window rate limits, and JWT revocation."""

    def __init__(self) -> None:
        self._redis: Optional[aioredis.Redis] = None
        self._redis_disabled_until: float = 0.0
        self._mem_cache: Dict[str, Tuple[float, str]] = {}
        self._mem_counters: Dict[str, Tuple[int, float]] = {}
        self._mem_revoked: Dict[str, float] = {}

    async def _get_redis(self) -> Optional[aioredis.Redis]:
        now = time.monotonic()
        if now < self._redis_disabled_until:
            return None
        if self._redis is None:
            try:
                client = aioredis.from_url(
                    str(settings.REDIS_URL),
                    encoding="utf-8",
                    decode_responses=True,
                    socket_connect_timeout=1.0,
                    socket_timeout=1.0,
                )
                await client.ping()
                self._redis = client
            except Exception:
                self._redis = None
                self._redis_disabled_until = now + 30.0
                return None
        return self._redis

    def _prune_memory(self) -> None:
        now = time.monotonic()
        if len(self._mem_cache) > 512:
            expired = [k for k, (exp, _) in self._mem_cache.items() if exp <= now]
            for k in expired:
                self._mem_cache.pop(k, None)
        if len(self._mem_counters) > 2048:
            expired = [k for k, (_, exp) in self._mem_counters.items() if exp <= now]
            for k in expired:
                self._mem_counters.pop(k, None)
        if len(self._mem_revoked) > 2048:
            expired = [k for k, exp in self._mem_revoked.items() if exp <= now]
            for k in expired:
                self._mem_revoked.pop(k, None)

    async def ping(self) -> str:
        """Check cache store health without throwing if Redis is absent locally."""
        client = await self._get_redis()
        if client is not None:
            try:
                await client.ping()
                return "redis"
            except Exception:
                self._redis = None
                self._redis_disabled_until = time.monotonic() + 30.0
        return "memory-fallback"

    async def get_json(self, key: str) -> Optional[Any]:
        client = await self._get_redis()
        if client is not None:
            try:
                raw = await client.get(key)
                return json.loads(raw) if raw is not None else None
            except Exception:
                pass
        entry = self._mem_cache.get(key)
        if not entry:
            return None
        expires_at, raw = entry
        if time.monotonic() >= expires_at:
            self._mem_cache.pop(key, None)
            return None
        return json.loads(raw)

    async def set_json(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        ttl = ttl_seconds or settings.REDIS_CACHE_TTL_SECONDS
        serialized = json.dumps(value, default=str)
        client = await self._get_redis()
        if client is not None:
            try:
                await client.setex(key, ttl, serialized)
                return
            except Exception:
                pass
        self._prune_memory()
        self._mem_cache[key] = (time.monotonic() + ttl, serialized)

    async def delete(self, key: str) -> None:
        client = await self._get_redis()
        if client is not None:
            try:
                await client.delete(key)
            except Exception:
                pass
        self._mem_cache.pop(key, None)

    async def delete_prefix(self, prefix: str) -> None:
        client = await self._get_redis()
        if client is not None:
            try:
                keys = [k async for k in client.scan_iter(match=f"{prefix}*")]
                if keys:
                    await client.delete(*keys)
            except Exception:
                pass
        for k in [k for k in self._mem_cache if k.startswith(prefix)]:
            self._mem_cache.pop(k, None)

    async def check_rate_limit(
        self,
        key: str,
        max_attempts: int,
        window_seconds: int,
        increment: bool = True,
    ) -> Tuple[bool, int]:
        """
        Enforce fixed-window counter rate limits.
        Returns (allowed, retry_after_seconds).
        """
        if not settings.RATE_LIMIT_ENABLED:
            return True, 0

        namespaced = f"rl:{key}"
        client = await self._get_redis()
        if client is not None:
            try:
                if increment:
                    count = await client.incr(namespaced)
                    if count == 1:
                        await client.expire(namespaced, window_seconds)
                    ttl = await client.ttl(namespaced)
                else:
                    raw = await client.get(namespaced)
                    count = int(raw) if raw is not None else 0
                    ttl = await client.ttl(namespaced)
                is_allowed = (count <= max_attempts) if increment else (count < max_attempts)
                retry_after = max(int(ttl or window_seconds), 1)
                return is_allowed, (0 if is_allowed else retry_after)
            except Exception:
                pass

        self._prune_memory()
        now = time.monotonic()
        count, reset_at = self._mem_counters.get(namespaced, (0, now + window_seconds))
        if now >= reset_at:
            count = 0
            reset_at = now + window_seconds
        if increment:
            count += 1
            self._mem_counters[namespaced] = (count, reset_at)
        retry_after = max(int(reset_at - now), 1)
        is_allowed = (count <= max_attempts) if increment else (count < max_attempts)
        return is_allowed, (0 if is_allowed else retry_after)

    async def reset_rate_limit(self, key: str) -> None:
        namespaced = f"rl:{key}"
        client = await self._get_redis()
        if client is not None:
            try:
                await client.delete(namespaced)
            except Exception:
                pass
        self._mem_counters.pop(namespaced, None)

    async def revoke_token(self, jti: str, ttl_seconds: int = 86400) -> None:
        if not jti:
            return
        ttl = max(int(ttl_seconds), 60)
        namespaced = f"revoked_jti:{jti}"
        client = await self._get_redis()
        if client is not None:
            try:
                await client.setex(namespaced, ttl, "1")
                return
            except Exception:
                pass
        self._prune_memory()
        self._mem_revoked[namespaced] = time.monotonic() + ttl

    async def is_token_revoked(self, jti: Optional[str]) -> bool:
        if not jti:
            return False
        namespaced = f"revoked_jti:{jti}"
        client = await self._get_redis()
        if client is not None:
            try:
                return bool(await client.exists(namespaced))
            except Exception:
                pass
        exp = self._mem_revoked.get(namespaced)
        if exp is None:
            return False
        if time.monotonic() >= exp:
            self._mem_revoked.pop(namespaced, None)
            return False
        return True


cache_store = CacheAndSecurityStore()
