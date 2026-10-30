import asyncio
import time
from dataclasses import dataclass

import pytest
from pydantic import BaseModel
from sqlmodel import delete

from app.db import session_scope
from app.modules.accounts.models import Account
from app.modules.accounts.platforms import PLATFORMS, Action, ActionResult, PlatformError, PlatformPlugin
from app.modules.tasks.models import Task
from app.modules.tasks.runner import JobSpec, classify, runner
from tests.conftest import ADMIN_EMAIL, login, wait_for


def _task(client, task_id):
    return next(t for t in client.get("/api/tasks?limit=1000").json() if t["id"] == task_id)


def _status(client, task_id, status):
    return wait_for(lambda: (t := _task(client, task_id))["status"] == status and t, timeout=8)


def _logs(client, task_id):
    return [x["line"] for x in client.get(f"/api/tasks/{task_id}/logs").json()]


@pytest.fixture(autouse=True)
def quiet_queue(client):
    """Nothing from an earlier test competes for the runner's slots."""
    with session_scope() as s:
        s.exec(delete(Task))
        s.exec(delete(Account))
        s.commit()
    yield
    with session_scope() as s:
        s.exec(delete(Task))
        s.exec(delete(Account))
        s.commit()


# ---- restarts ----


def test_graceful_restart_runs_the_task_again(anon):
    login(anon, ADMIN_EMAIL)
    task = anon.post("/api/tasks", json={"name": "slow", "params": {"steps": 50, "delay": 0.2}}).json()
    _status(anon, task["id"], "running")
    wait_for(lambda: _task(anon, task["id"])["progress"] > 0)

    anon.__exit__(None, None, None)  # lifespan shutdown
    with session_scope() as s:
        row = s.get(Task, task["id"])
        assert row.status == "pending" and row.progress == 0
    anon.__enter__()

    login(anon, ADMIN_EMAIL)
    assert _status(anon, task["id"], "running")["attempt"] == 1  # an interruption costs no attempt
    assert "Backend stopping" in _logs(anon, task["id"])
    anon.post(f"/api/tasks/{task['id']}/stop")
    _status(anon, task["id"], "stopped")


def test_crash_recovery_requeues_resumable_and_fails_the_rest(client, monkeypatch):
    async def noop(ctx):
        pass

    monkeypatch.setitem(runner.jobs, "fragile", JobSpec(run=noop))
    # what a killed process leaves behind
    with session_scope() as s:
        s.add(Task(id="crash-demo", name="a", job="demo", status="running", params={"steps": 1, "delay": 0}, attempt=1))
        s.add(Task(id="crash-frag", name="b", job="fragile", status="running", attempt=1))
        s.add(Task(id="crash-gone", name="c", job="no-such-job", status="pending"))
        s.commit()

    runner._recover()
    runner.wake()
    assert _status(client, "crash-demo", "done")["attempt"] == 1
    assert "Interrupted" in _task(client, "crash-frag")["error"]
    assert _task(client, "crash-frag")["status"] == "failed"
    assert "no longer available" in _task(client, "crash-gone")["error"]


# ---- limits ----


@pytest.fixture
def tracked(monkeypatch):
    """A job that records how many of its kind run at once, per lock."""
    state = {"now": 0, "peak": 0, "release": None}

    class Params(BaseModel):
        lock: str = ""
        group: str | None = None

    async def job(ctx):
        state["now"] += 1
        state["peak"] = max(state["peak"], state["now"])
        await asyncio.sleep(0.15)
        state["now"] -= 1

    spec = JobSpec(
        run=job, params=Params, locks=lambda p: [p.lock] if p.lock else [], group=lambda p: p.group, resumable=True
    )
    monkeypatch.setitem(runner.jobs, "tracked", spec)
    return state


def _submit(client, **params):
    r = client.post("/api/tasks", json={"job": "tracked", "name": "t", "params": params})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_same_lock_never_runs_at_once(client, tracked):
    ids = [_submit(client, lock="account:1") for _ in range(4)]
    for i in ids:
        _status(client, i, "done")
    assert tracked["peak"] == 1


def test_different_locks_run_together(client, tracked):
    ids = [_submit(client, lock=f"account:{n}") for n in range(2)]
    for i in ids:
        _status(client, i, "done")
    assert tracked["peak"] == 2


def test_group_limit(client, tracked):
    ids = [_submit(client, group="platform:x") for _ in range(3)]
    for i in ids:
        _status(client, i, "done")
    assert tracked["peak"] == 1

    tracked["peak"] = 0
    client.put("/api/settings", json={"group_concurrency": "2"})
    wait_for(lambda: runner._group_limit == 2)
    ids = [_submit(client, group="platform:x") for _ in range(2)]
    for i in ids:
        _status(client, i, "done")
    client.put("/api/settings", json={"group_concurrency": "1"})
    wait_for(lambda: runner._group_limit == 1)
    assert tracked["peak"] == 2


def test_concurrency_setting_is_global(client, tracked):
    client.put("/api/settings", json={"concurrency": "1"})
    wait_for(lambda: runner._limit == 1)
    ids = [_submit(client) for _ in range(3)]
    for i in ids:
        _status(client, i, "done")
    client.put("/api/settings", json={"concurrency": "2"})
    wait_for(lambda: runner._limit == 2)
    assert tracked["peak"] == 1


# ---- retries ----


def _flaky(monkeypatch, exc, fail_times=99, **spec):
    calls = {"n": 0}

    async def job(ctx):
        calls["n"] += 1
        if calls["n"] <= fail_times:
            raise exc

    monkeypatch.setitem(runner.jobs, "flaky", JobSpec(run=job, retry_delay=0.01, **spec))
    return calls


def _start_flaky(client):
    return client.post("/api/tasks", json={"job": "flaky", "name": "f"}).json()["id"]


def test_transient_failure_retries_then_succeeds(client, monkeypatch):
    calls = _flaky(monkeypatch, ConnectionError("down"), fail_times=2, max_attempts=3)
    t = _status(client, _start_flaky(client), "done")
    assert calls["n"] == 3 and t["attempt"] == 3 and t["error"] is None and t["error_category"] is None
    assert any("Retrying" in x for x in _logs(client, t["id"]))


def test_transient_failure_stops_at_max_attempts(client, monkeypatch):
    calls = _flaky(monkeypatch, TimeoutError("slow"), max_attempts=2)
    t = _status(client, _start_flaky(client), "failed")
    assert calls["n"] == 2 and t["error_category"] == "network"


def test_permanent_failure_does_not_retry(client, monkeypatch):
    calls = _flaky(monkeypatch, PlatformError("Token expired", "auth"), max_attempts=5)
    t = _status(client, _start_flaky(client), "failed")
    assert calls["n"] == 1 and t["error_category"] == "auth" and t["error"] == "Token expired"


def test_manual_retry(client, monkeypatch):
    calls = _flaky(monkeypatch, ValueError("bug"), fail_times=1)
    task_id = _start_flaky(client)
    assert _status(client, task_id, "failed")["error_category"] == "internal"

    assert client.post(f"/api/tasks/{task_id}/retry").json() == {"ok": True}
    t = _status(client, task_id, "done")
    assert calls["n"] == 2 and t["attempt"] == 1
    seqs = [x["seq"] for x in client.get(f"/api/tasks/{task_id}/logs").json()]
    assert seqs == sorted(set(seqs))  # the log numbering carries on
    assert client.post(f"/api/tasks/{task_id}/retry").status_code == 409  # done: nothing to retry


def test_stop_a_task_waiting_to_retry(client, monkeypatch):
    async def job(ctx):
        raise ConnectionError("down")

    monkeypatch.setitem(runner.jobs, "flaky", JobSpec(run=job, max_attempts=3, retry_delay=60))
    task_id = _start_flaky(client)
    wait_for(lambda: (t := _task(client, task_id))["status"] == "pending" and t["attempt"] == 1)
    assert client.post(f"/api/tasks/{task_id}/stop").json() == {"ok": True}
    assert _task(client, task_id)["status"] == "stopped"


def test_classify():
    assert classify(ConnectionError()) == ("network", True)
    assert classify(TimeoutError()) == ("network", True)
    assert classify(ValueError()) == ("internal", False)
    assert classify(PlatformError("x", "rate_limit", True)) == ("rate_limit", True)
    assert classify(PlatformError("x")) == ("platform", False)


# ---- bulk actions on accounts ----


@dataclass(frozen=True)
class FakePlugin(PlatformPlugin):
    calls: list = None  # type: ignore[assignment]
    fail: dict = None  # type: ignore[assignment]
    delay: float = 0

    async def run_action(self, action_id, account):
        self.calls.append(account.email)
        await asyncio.sleep(self.delay)
        if account.email in self.fail:
            raise self.fail[account.email]
        return ActionResult(validity="valid", message="fine")


@pytest.fixture
def fake(monkeypatch):
    def make(key="fake", fail=None, delay=0):
        plugin = FakePlugin(
            key=key,
            label=key.title(),
            color="#000",
            actions=(Action("check", {"en": "Check", "vi": "Kiểm tra"}),),
            calls=[],
            fail=fail if fail is not None else {},
            delay=delay,
        )
        monkeypatch.setitem(PLATFORMS, key, plugin)
        return plugin

    return make


def _add(client, platform, n, prefix="u"):
    return [
        client.post("/api/accounts", json={"platform": platform, "email": f"{prefix}{i}@example.com"}).json()["id"]
        for i in range(n)
    ]


def test_bulk_action_runs_and_reports_each_account(client, fake):
    plugin = fake()
    ids = _add(client, "fake", 3)
    other = _add(client, "grok", 1, "g")  # no such action there

    r = client.post("/api/accounts/actions/check", json={"ids": [*ids, *other], "language": "vi-VN"}).json()
    assert r["skipped"] == 1 and len(r["tasks"]) == 1
    assert r["tasks"][0]["name"] == "Fake: Kiểm tra (3)"
    assert "locks" not in r["tasks"][0] and "params" not in r["tasks"][0]

    t = _status(client, r["tasks"][0]["id"], "done")
    assert t["progress"] == 100 and sorted(plugin.calls) == ["u0@example.com", "u1@example.com", "u2@example.com"]
    assert {a["validity"] for a in client.get("/api/accounts?platform=fake").json()} == {"valid"}
    assert "u0@example.com: fine" in _logs(client, t["id"])


def test_bulk_action_makes_one_task_per_platform(client, fake):
    fake("fake"), fake("other")
    ids = [*_add(client, "fake", 1), *_add(client, "other", 1, "o")]
    r = client.post("/api/accounts/actions/check", json={"ids": ids}).json()
    assert len(r["tasks"]) == 2
    for t in r["tasks"]:
        _status(client, t["id"], "done")


def test_bulk_action_retries_only_what_failed(client, fake):
    fail = {"u1@example.com": PlatformError("Blip", "network", transient=True)}
    plugin = fake(fail=fail)
    ids = _add(client, "fake", 3)
    monkey = runner.jobs["accounts.action"]
    original, monkey.retry_delay = monkey.retry_delay, 0.05
    try:
        task_id = client.post("/api/accounts/actions/check", json={"ids": ids}).json()["tasks"][0]["id"]
        wait_for(lambda: plugin.calls.count("u1@example.com") >= 2, timeout=8)
        fail.clear()  # the blip is over
        t = _status(client, task_id, "done")
    finally:
        monkey.retry_delay = original
    assert plugin.calls.count("u0@example.com") == 1 and plugin.calls.count("u2@example.com") == 1
    assert t["attempt"] >= 2


def test_bulk_action_failure_keeps_category(client, fake):
    fake(fail={"u0@example.com": PlatformError("Expired", "auth")})
    ids = _add(client, "fake", 2)
    task_id = client.post("/api/accounts/actions/check", json={"ids": ids}).json()["tasks"][0]["id"]
    t = _status(client, task_id, "failed")
    assert t["error"] == "1/2 accounts failed" and t["error_category"] == "auth" and t["attempt"] == 1
    assert any(x.startswith("ERROR: u0@example.com") for x in _logs(client, task_id))


def test_account_deleted_during_the_task_is_skipped(client, fake):
    plugin = fake(delay=0.2)
    ids = _add(client, "fake", 2)
    task_id = client.post("/api/accounts/actions/check", json={"ids": ids}).json()["tasks"][0]["id"]
    wait_for(lambda: len(plugin.calls) == 1)
    other = ids[1] if plugin.calls[0] == "u0@example.com" else ids[0]  # whichever hasn't started
    client.delete(f"/api/accounts/{other}")
    _status(client, task_id, "done")
    assert len(plugin.calls) == 1
    assert f"Skipped {other}: account deleted" in _logs(client, task_id)


def test_no_account_is_worked_on_twice_at_once(client, fake):
    plugin = fake(delay=0.2)
    [account_id] = _add(client, "fake", 1)
    first = client.post("/api/accounts/actions/check", json={"ids": [account_id]}).json()["tasks"][0]["id"]
    _status(client, first, "running")

    # a second task waits, and the direct action is refused
    second = client.post("/api/accounts/actions/check", json={"ids": [account_id]}).json()["tasks"][0]["id"]
    direct = client.post(f"/api/accounts/{account_id}/actions/check")
    assert direct.status_code == 409 and direct.json()["code"] == "account_busy"
    assert _task(client, second)["status"] == "pending"

    _status(client, first, "done")
    _status(client, second, "done")
    assert len(plugin.calls) == 2
    assert client.post(f"/api/accounts/{account_id}/actions/check").status_code == 200  # free again


def test_a_direct_action_holds_tasks_back(client, fake):
    plugin = fake(delay=0.3)
    [account_id] = _add(client, "fake", 1)
    assert runner.try_hold(f"account:{account_id}")
    assert not runner.try_hold(f"account:{account_id}")
    try:
        task_id = client.post("/api/accounts/actions/check", json={"ids": [account_id]}).json()["tasks"][0]["id"]
        runner.wake()
        time.sleep(0.3)  # time for the dispatcher to look, and leave it
        assert _task(client, task_id)["status"] == "pending" and plugin.calls == []
    finally:
        runner.release(f"account:{account_id}")
    _status(client, task_id, "done")


def test_bulk_action_rules(client, fake, make_user):
    fake()
    ids = _add(client, "fake", 2)
    assert client.post("/api/accounts/actions/nope", json={"ids": ids}).status_code == 404
    assert client.post("/api/accounts/actions/check", json={"ids": []}).status_code == 422

    assert make_user(["viewer"]).post("/api/accounts/actions/check", json={"ids": ids}).status_code == 403
    too_many = [f"x{i}" for i in range(51)]
    assert make_user(["user"]).post("/api/accounts/actions/check", json={"ids": too_many}).status_code == 402


def test_the_job_cannot_be_started_through_the_generic_endpoint(client):
    # it would skip accounts.write and the plan's bulk limit
    assert "accounts.action" not in client.get("/api/tasks/jobs").json()
    r = client.post(
        "/api/tasks", json={"job": "accounts.action", "params": {"platform": "x", "action": "y", "ids": []}}
    )
    assert r.status_code == 400
