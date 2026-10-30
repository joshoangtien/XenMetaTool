import asyncio
import threading
import time

from app.services.cache import MemoryCache
from app.services.events import EventBus


async def test_bus_prefix_filtering():
    bus = EventBus()
    await bus.start()
    tasks_sub = bus.subscribe("task.")
    all_sub = bus.subscribe()
    bus.publish("task.updated", {"id": 1})
    bus.publish("accounts.changed", {})
    assert (await tasks_sub.queue.get()).topic == "task.updated"
    assert tasks_sub.queue.empty()
    assert [(await all_sub.queue.get()).topic for _ in range(2)] == ["task.updated", "accounts.changed"]


async def test_bus_publish_from_worker_thread():
    bus = EventBus()
    await bus.start()
    sub = bus.subscribe()
    threading.Thread(target=bus.publish, args=("x", 1)).start()  # e.g. a sync FastAPI route
    event = await asyncio.wait_for(sub.queue.get(), 2)
    assert event.topic == "x" and event.data == 1


async def test_slow_subscriber_is_dropped():
    bus = EventBus()
    await bus.start()
    sub = bus.subscribe(maxsize=2)
    for i in range(5):
        bus.publish("x", i)
    assert sub.overflowed and sub not in bus._subs


def test_memory_cache_ttl():
    c = MemoryCache()
    c.set("k", {"a": 1}, ttl=0.05)
    assert c.get("k") == {"a": 1}
    time.sleep(0.06)
    assert c.get("k") is None
    calls = []
    assert c.get_or_set("k", lambda: calls.append(1) or 5, ttl=10) == 5
    assert c.get_or_set("k", lambda: calls.append(1) or 6, ttl=10) == 5
    assert len(calls) == 1


def test_event_visibility_per_user_and_permission():
    from app.core import permissions
    from app.modules.auth.principal import Principal
    from app.modules.system.router import visible_to
    from app.services.events import Event

    permissions.register({}, {"accounts.": "accounts.read"})
    viewer = Principal(user_id="u1", email="", name="", grants=["accounts.read"], plan="free")
    nobody = Principal(user_id="u2", email="", name="", grants=[], plan="free")
    assert visible_to(Event("accounts.changed"), viewer)
    assert not visible_to(Event("accounts.changed"), nobody)
    assert visible_to(Event("notification", user="u2"), nobody)
    assert not visible_to(Event("notification", user="u2"), viewer)
    assert "user" not in Event("x", user="u1").json()  # target never leaks to clients
