"""Fixed-window rate limiting on top of the shared cache (works across instances with Redis)."""

from fastapi import HTTPException, Request

from app.services.cache import get_cache


def client_ip(request: Request) -> str:
    # Behind the bundled nginx the peer is the proxy; it sets X-Forwarded-For. Only the last hop is trusted.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def hit(key: str, limit: int, window_seconds: int) -> bool:
    """Count one hit; False once the limit is exceeded in the current window."""
    return get_cache().incr(f"rl:{key}", window_seconds) <= limit


def count(key: str) -> int:
    return int(get_cache().get(f"rl:{key}") or 0)


def enforce(key: str, limit: int, window_seconds: int) -> None:
    if not hit(key, limit, window_seconds):
        raise HTTPException(429, "Too many attempts, try again later", headers={"Retry-After": str(window_seconds)})


def reset(key: str) -> None:
    get_cache().delete(f"rl:{key}")
