"""Realtime event bus.

`bus.publish(topic, data)` is fire-and-forget and safe to call from sync route handlers (threadpool),
async code and background jobs. Subscribers (the SSE endpoint, the task runner) receive events whose
topic matches one of their prefixes.

- MemoryBus: single process (local / desktop).
- RedisBus:  `XENMETA_REDIS_URL` set — every instance behind the load balancer sees every event.

Topic convention: `<module>.<thing>[.<verb>]`, e.g. `task.updated`, `accounts.changed`, `notification`.
"""

import asyncio
import contextlib
import json
import logging
import threading
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass, field
from typing import Any

log = logging.getLogger(__name__)

CHANNEL = "xenmeta:events"
INSTANCE_ID = uuid.uuid4().hex[:8]


@dataclass
class Event:
    topic: str
    data: Any = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    ts: float = field(default_factory=time.time)
    origin: str = INSTANCE_ID
    # set → delivered only to this user's streams (never serialised to clients)
    user: str | None = None

    def json(self) -> str:
        d = asdict(self)
        d.pop("user")
        return json.dumps(d, default=str, separators=(",", ":"))

    def wire(self) -> str:
        """Full form for instance-to-instance transport (keeps the target user)."""
        return json.dumps(asdict(self), default=str, separators=(",", ":"))


class Subscription:
    def __init__(self, bus: "EventBus", prefixes: tuple[str, ...], maxsize: int) -> None:
        self._bus = bus
        self.prefixes = prefixes
        self.queue: asyncio.Queue[Event | None] = asyncio.Queue(maxsize)
        self.overflowed = False

    def matches(self, topic: str) -> bool:
        return not self.prefixes or topic.startswith(self.prefixes)

    def offer(self, event: Event) -> None:
        try:
            self.queue.put_nowait(event)
        except asyncio.QueueFull:
            # slow consumer: drop it rather than grow memory; the client reconnects and resyncs
            self.overflowed = True
            self.close()

    def close(self) -> None:
        self._bus._subs.discard(self)
        with contextlib.suppress(asyncio.QueueFull):
            self.queue.put_nowait(None)

    def __aiter__(self) -> AsyncIterator[Event]:
        return self._iter()

    async def _iter(self) -> AsyncIterator[Event]:
        while (event := await self.queue.get()) is not None:
            yield event


class EventBus:
    def __init__(self) -> None:
        self._subs: set[Subscription] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: int | None = None

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._thread = threading.get_ident()

    async def stop(self) -> None:
        for sub in list(self._subs):
            sub.close()

    def subscribe(self, *prefixes: str, maxsize: int = 1000) -> Subscription:
        sub = Subscription(self, prefixes, maxsize)
        self._subs.add(sub)
        return sub

    def publish(self, topic: str, data: Any = None, *, user: str | None = None) -> Event:
        event = Event(topic, data, user=user)
        if self._loop is None or threading.get_ident() == self._thread:
            self._send(event)
        else:
            self._loop.call_soon_threadsafe(self._send, event)
        return event

    def _send(self, event: Event) -> None:
        self._dispatch(event)

    def _dispatch(self, event: Event) -> None:
        for sub in list(self._subs):
            if sub.matches(event.topic):
                sub.offer(event)


MemoryBus = EventBus


class RedisBus(EventBus):
    def __init__(self, url: str) -> None:
        super().__init__()
        self._url = url
        self._outbox: asyncio.Queue[Event] = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        import redis.asyncio as redis  # optional dependency (`uv sync --extra server`)

        await super().start()
        self._redis = redis.from_url(self._url)
        self._pubsub = self._redis.pubsub()
        await self._pubsub.subscribe(CHANNEL)
        self._tasks = [asyncio.create_task(self._sender()), asyncio.create_task(self._listener())]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await super().stop()
        await self._pubsub.aclose()
        await self._redis.aclose()

    def _send(self, event: Event) -> None:
        self._outbox.put_nowait(event)  # single sender task keeps publish order

    async def _sender(self) -> None:
        while True:
            event = await self._outbox.get()
            try:
                await self._redis.publish(CHANNEL, event.wire())
            except Exception:  # noqa: BLE001 — never kill the sender; fall back to local delivery
                log.exception("redis publish failed; delivering locally only")
                self._dispatch(event)

    async def _listener(self) -> None:
        while True:
            try:
                async for msg in self._pubsub.listen():
                    if msg.get("type") == "message":
                        self._dispatch(Event(**json.loads(msg["data"])))
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("redis listener error; retrying")
                await asyncio.sleep(1)


bus: EventBus = MemoryBus()


def configure(redis_url: str) -> EventBus:
    global bus
    bus = RedisBus(redis_url) if redis_url else MemoryBus()
    return bus


def get_bus() -> EventBus:
    return bus


def notify(title: str, message: str = "", level: str = "info", *, user: str | None = None, **extra: Any) -> None:
    """User-facing notification (bell + toast in the UI). `user` → only that user sees it."""
    bus.publish("notification", {"level": level, "title": title, "message": message, **extra}, user=user)
