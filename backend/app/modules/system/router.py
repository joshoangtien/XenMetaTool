import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app import __version__
from app.core import permissions as perms
from app.core.config import Settings, get_settings
from app.db import get_session
from app.modules.auth.principal import Principal, get_principal, principal_from_token, require_permission
from app.modules.system import registry
from app.modules.system.models import Setting
from app.services.events import INSTANCE_ID, Event, get_bus

public = APIRouter(tags=["system"])
router = APIRouter(tags=["system"])

HEARTBEAT_SECONDS = 15
MAX_VALUE_LEN = 2000


@public.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/system/info")
def info(request: Request, settings: Settings = Depends(get_settings), _: Principal = Depends(get_principal)) -> dict:
    return {
        "version": __version__,
        "env": settings.env,
        "instance": INSTANCE_ID,
        "modules": request.app.state.modules,
        "realtime": "redis" if settings.redis_url else "memory",
    }


# ---- settings ----


@router.get("/settings", dependencies=[Depends(require_permission("settings.read"))])
def get_settings_values(s: Session = Depends(get_session)) -> dict[str, str]:
    stored = {row.key: row.value for row in s.exec(select(Setting)).all()}
    return {k: stored.get(k, v) for k, v in registry.DEFAULTS.items()}


@router.put("/settings", dependencies=[Depends(require_permission("settings.write"))])
def put_settings(body: dict[str, str], s: Session = Depends(get_session)) -> dict[str, bool]:
    unknown = set(body) - set(registry.DEFAULTS)
    if unknown:
        raise HTTPException(422, f"Unknown setting(s): {', '.join(sorted(unknown))}")
    if any(len(v) > MAX_VALUE_LEN for v in body.values()):
        raise HTTPException(422, f"Setting values are limited to {MAX_VALUE_LEN} characters")
    for k, v in body.items():
        row = s.get(Setting, k) or Setting(key=k)
        row.value = v
        s.add(row)
    s.commit()
    get_bus().publish("settings.changed", {"keys": sorted(body)})
    return {"ok": True}


# ---- realtime ----


def _sse(event: Event) -> str:
    return f"id: {event.id}\ndata: {event.json()}\n\n"


def visible_to(event: Event, p: Principal) -> bool:
    """Per-user delivery: targeted events reach only their user; topics may require a permission."""
    if event.user is not None and event.user != p.user_id:
        return False
    needed = perms.event_permission(event.topic)
    return needed is None or p.can(needed)


@router.get("/events")
async def events(
    request: Request,
    topics: str = Query("", description="comma-separated topic prefixes; empty = all"),
    principal: Principal = Depends(get_principal),
    settings: Settings = Depends(get_settings),
):
    """Single multiplexed Server-Sent Events stream for the whole UI.

    The first event is `system.hello` (server version + instance) so clients can detect upgrades and
    resync after a reconnect. A comment line is sent every 15s to keep proxies from closing the stream.
    Each event is filtered for the caller (permissions, targeted user). The session is re-checked on
    every heartbeat; when the access token expires or is revoked the stream ends and the client
    reconnects with a fresh token."""
    prefixes = tuple(p.strip() for p in topics.split(",") if p.strip())
    token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    bus = get_bus()
    sub = bus.subscribe(*prefixes)

    async def stream():
        p = principal
        try:
            yield "retry: 3000\n\n"
            yield _sse(Event("system.hello", {"version": __version__, "instance": INSTANCE_ID}))
            while True:
                try:
                    event = await asyncio.wait_for(sub.queue.get(), HEARTBEAT_SECONDS)
                except TimeoutError:
                    refreshed = await asyncio.to_thread(principal_from_token, token, settings)
                    if refreshed is None:
                        break  # expired / revoked → client reconnects (and refreshes its token)
                    p = refreshed
                    yield ": ping\n\n"
                    continue
                if event is None:
                    break
                if visible_to(event, p):
                    yield _sse(event)
        finally:
            sub.close()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},  # nginx: don't buffer SSE
    )
