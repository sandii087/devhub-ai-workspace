"""In-process sliding-window rate limiting.

The free-tier deployment runs one web instance, so an in-memory limiter is a
reasonable first line of defense against accidental or abusive bursts.  When
the service is scaled horizontally, move this state to a shared store (for
example Redis or PostgreSQL) so limits are enforced across instances.
"""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Depends, HTTPException, status

from .auth import require_permission
from .config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._last_prune = 0.0

    def check(
        self, key: str, limit: int, window_seconds: int, *, now: float | None = None
    ) -> tuple[bool, int]:
        """Record an event if allowed.

        Returns ``(allowed, retry_after_seconds)``.  Rejected requests do not
        consume capacity.
        """
        current = time.monotonic() if now is None else now
        cutoff = current - window_seconds
        with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                retry_after = max(1, math.ceil(window_seconds - (current - events[0])))
                return False, retry_after
            events.append(current)
            # Opportunistically prune stale buckets so one-off keys do not grow
            # memory without bound.
            if current - self._last_prune > max(window_seconds, 60):
                stale = [k for k, v in self._events.items() if not v or v[-1] <= cutoff]
                for stale_key in stale:
                    del self._events[stale_key]
                self._last_prune = current
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
            self._last_prune = 0.0


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    allowed, retry_after = rate_limiter.check(key, limit, window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded; try again later",
            headers={"Retry-After": str(retry_after)},
        )


def rate_limited(
    scope: str, limit_setting: str, permission: str = "use_ai_assistant"
) -> Callable:
    """FastAPI dependency combining authentication, RBAC and rate limiting."""

    async def dependency(current_user: dict = Depends(require_permission(permission))) -> dict:
        settings = get_settings()
        limit = getattr(settings, limit_setting)
        enforce_rate_limit(
            f"{scope}:{current_user['id']}",
            limit,
            settings.rate_limit_window_seconds,
        )
        return current_user

    return dependency
