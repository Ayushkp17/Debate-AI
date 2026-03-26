"""
API authentication and rate limiting for the FastAPI server.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from collections import defaultdict

from fastapi import HTTPException, Request, Security
from fastapi.security import APIKeyHeader

from config.settings import get_settings


# ── API Key Auth ─────────────────────────────────────────────────────

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: str | None = Security(_api_key_header)) -> str:
    """FastAPI dependency — validates the X-API-Key header."""
    settings = get_settings()

    if not settings.api_secret_key or settings.api_secret_key.startswith(("YOUR_", "CHANGE_ME")):
        # No auth configured — allow all (dev mode)
        return "dev"

    if not api_key:
        raise HTTPException(status_code=401, detail="Missing API key")

    # Constant-time comparison to prevent timing attacks
    if not hmac.compare_digest(api_key, settings.api_secret_key):
        raise HTTPException(status_code=403, detail="Invalid API key")

    return api_key


# ── Rate Limiting ────────────────────────────────────────────────────

_rate_store: dict[str, list[float]] = defaultdict(list)
_RATE_LIMIT = 30          # requests per window
_RATE_WINDOW = 60.0       # seconds


def check_rate_limit(client_id: str) -> None:
    """Raise 429 if the client has exceeded the rate limit."""
    now = time.time()
    window_start = now - _RATE_WINDOW

    # Prune old entries
    _rate_store[client_id] = [t for t in _rate_store[client_id] if t > window_start]

    if len(_rate_store[client_id]) >= _RATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Max {_RATE_LIMIT} requests per {_RATE_WINDOW:.0f}s.",
        )

    _rate_store[client_id].append(now)
