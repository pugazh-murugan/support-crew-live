"""Small production guards: admin key for write endpoints and a per-IP rate limiter."""
from __future__ import annotations

import hmac
import threading
import time
from collections import defaultdict, deque

from fastapi import Header, HTTPException, Request

from app.config import get_settings


def admin_protected() -> bool:
    """True when write endpoints (upload/scrape) require the admin key."""
    s = get_settings()
    return bool(s.admin_api_key) or s.is_production


def require_admin(x_api_key: str | None = Header(default=None)) -> None:
    """Dependency for endpoints that change the knowledge base."""
    s = get_settings()
    if not s.admin_api_key:
        if s.is_production:
            # Fail closed: never expose write endpoints publicly without a key.
            raise HTTPException(403, "Admin endpoints are disabled: set ADMIN_API_KEY on the server")
        return  # local development: open
    if not x_api_key or not hmac.compare_digest(x_api_key.encode(), s.admin_api_key.encode()):
        raise HTTPException(401, "Invalid or missing admin API key")


class RateLimiter:
    """Sliding-window limiter keyed by client IP. In-memory: fine for the single-worker deployment."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: float = 60.0) -> float:
        """Record a hit. Returns 0 if allowed, otherwise seconds until the next slot frees up."""
        if limit <= 0:
            return 0.0
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= window:
                q.popleft()
            if len(q) >= limit:
                return max(1.0, window - (now - q[0]))
            q.append(now)
            if len(self._hits) > 5000:  # bound memory under many distinct IPs
                for k in [k for k, v in self._hits.items() if not v or now - v[-1] >= window]:
                    self._hits.pop(k, None)
            return 0.0


ask_limiter = RateLimiter()


def rate_limit_ask(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    wait = ask_limiter.check(ip, get_settings().rate_limit_per_minute)
    if wait:
        raise HTTPException(
            429, f"Too many questions. Try again in {int(wait)}s.", headers={"Retry-After": str(int(wait))}
        )
