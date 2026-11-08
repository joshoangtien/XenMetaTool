import asyncio
from datetime import timedelta

import httpx
import pytest

from app.db import session_scope, utcnow
from app.modules.workflows import service
from app.modules.workflows.models import Workflow
from app.modules.workflows.nodes import NodeError, check_host, compare
from app.modules.workflows.template import render
from tests.conftest import wait_for


def node(id_, type_, **params):
    return {"id": id_, "type": type_, "name": id_, "params": params, "position": {"x": 0, "y": 0}}


def edge(source, target, handle="main"):
    return {"id": f"{source}-{target}-{handle}", "source": source, "target": target, "sourceHandle": handle}


def finished(client, run_id):
    def check():
        r = client.get(f"/api/workflows/runs/{run_id}").json()
        return r if r["run"]["status"] in ("done", "failed", "stopped") else None

    return wait_for(check, timeout=10)


# ---- pure parts ----


def test_template_keeps_types_and_renders_text():
    scope = {"trigger": {"n": 3, "tags": ["a", "b"]}, "nodes": {"x": {"body": {"items": [{"id": 7}]}}}}
    assert render("{{ trigger.n }}", scope) == 3
    assert render("{{trigger.tags}}", scope) == ["a", "b"]
    assert render("id={{ nodes.x.body.items[0].id }}!", scope) == "id=7!"
    assert render("{{ trigger.tags.length }}", scope) == 2
    assert render("{{ nodes.missing.y }}", scope) is None
    assert render({"a": ["{{ trigger.n }}"]}, scope) == {"a": [3]}
    assert render("{{ __import__('os') }}", scope) is None  # paths only, nothing is evaluated


def test_compare_operators():
    assert compare("abc", "contains", "b")
    assert compare(["x", "y"], "contains", "y")
    assert not compare(["xy"], "contains", "x")
    assert compare("10", "gt", 9)
    assert compare("", "is_empty", None)
    assert compare("yes", "is_true", None)
    assert compare("a1", "regex", r"\d")
    with pytest.raises(NodeError):
        compare("x", "gt", 1)


def test_private_addresses_are_refused_when_not_allowed():
    with pytest.raises(NodeError, match="private"):
        asyncio.run(check_host(httpx.URL("http://127.0.0.1:8080/")))


# ---- API ----


def test_saving_rejects_graphs_that_cannot_run(client):
    no_trigger = {"name": "x", "nodes": [node("log_1", "log", message="hi")], "edges": []}
    assert client.post("/api/workflows", json=no_trigger).status_code == 422

    cycle = {
        "name": "x",
        "nodes": [node("t", "trigger.manual"), node("a", "log", message="a"), node("b", "log", message="b")],
        "edges": [edge("t", "a"), edge("a", "b"), edge("b", "a")],
    }
    r = client.post("/api/workflows", json=cycle)
    assert r.status_code == 422 and "cycle" in r.json()["detail"]

    bad_handle = {
        "name": "x",
        "nodes": [node("t", "trigger.manual"), node("a", "log")],
        "edges": [edge("t", "a", "true")],
    }
    assert client.post("/api/workflows", json=bad_handle).status_code == 422

    bad_param = {"name": "x", "nodes": [node("t", "trigger.manual"), node("d", "flow.delay", seconds=-1)], "edges": []}
    assert client.post("/api/workflows", json=bad_param).status_code == 422

    templated = {
        "name": "x",
        "nodes": [node("t", "trigger.manual"), node("d", "flow.delay", seconds="{{ trigger.s }}")],
    }
    assert client.post("/api/workflows", json=templated).status_code == 200  # checked when it runs


def test_manual_run_follows_branches_and_loops(client):
    body = {
        "name": "Branches",
        "nodes": [
            node("t", "trigger.manual"),
            node("set", "data.set", fields=[{"key": "who", "value": "{{ trigger.name }}"}, {"key": "n", "value": 2}]),
            node("check", "flow.if", left="{{ nodes.set.n }}", operator="gte", right="2"),
            node("yes", "log", message="hello {{ nodes.set.who }}"),
            node("no", "log", message="never"),
            node("each", "flow.loop", items="{{ trigger.items }}"),
            node("item", "log", message="item {{ index }}={{ item }}"),
            node("after", "log", message="done"),
        ],
        "edges": [
            edge("t", "set"),
            edge("set", "check"),
            edge("check", "yes", "true"),
            edge("check", "no", "false"),
            edge("yes", "each"),
            edge("each", "item", "item"),
            edge("each", "after", "done"),
        ],
    }
    wf = client.post("/api/workflows", json=body).json()
    run = client.post(f"/api/workflows/{wf['id']}/run", json={"input": {"name": "Ann", "items": ["a", "b"]}}).json()
    result = finished(client, run["id"])

    assert result["run"]["status"] == "done", result
    nodes = result["nodes"]
    assert nodes["set"]["output"] == {"who": "Ann", "n": 2}
    assert nodes["yes"]["output"] == {"message": "hello Ann"}
    assert "no" not in nodes
    assert nodes["item"]["runs"] == 2
    lines = [x["line"] for x in result["logs"]]
    assert "[item] item 0=a" in lines and "[item] item 1=b" in lines and "[after] done" in lines

    runs = client.get(f"/api/workflows/{wf['id']}/runs").json()
    assert [r["id"] for r in runs] == [run["id"]] and runs[0]["trigger"] == "manual"
    assert client.get(f"/api/workflows/{wf['id']}").json()["last_status"] == "done"


def test_errors_stop_the_run_or_follow_the_error_branch(client):
    failing = {
        "name": "Fails",
        "nodes": [node("t", "trigger.manual"), node("stop", "flow.stop", mode="error", message="boom")],
        "edges": [edge("t", "stop")],
    }
    wf = client.post("/api/workflows", json=failing).json()
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])
    assert result["run"]["status"] == "failed" and "boom" in result["run"]["error"]
    assert result["nodes"]["stop"]["status"] == "failed"

    branch = node("d", "flow.if", left="x", operator="gt", right="1")
    branch["onError"] = "branch"
    handled = {
        "name": "Handled",
        "nodes": [node("t", "trigger.manual"), branch, node("oops", "log", message="{{ nodes.d.error }}")],
        "edges": [edge("t", "d"), edge("d", "oops", "error")],
    }
    wf = client.post("/api/workflows", json=handled).json()
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])
    assert result["run"]["status"] == "done"
    assert "not a number" in result["nodes"]["oops"]["output"]["message"]


def test_webhook_starts_only_an_enabled_workflow(client, anon):
    body = {
        "name": "Hook",
        "nodes": [node("t", "trigger.webhook"), node("l", "log", message="got {{ trigger.body.v }}")],
        "edges": [edge("t", "l")],
    }
    wf = client.post("/api/workflows", json=body).json()
    key = wf["webhook_key"]
    assert key
    headers = {"Authorization": ""}
    assert anon.post(f"/api/workflows/hooks/{key}", json={"v": 1}, headers=headers).status_code == 404  # disabled

    client.post(f"/api/workflows/{wf['id']}/enabled", json={"enabled": True})
    r = anon.post(f"/api/workflows/hooks/{key}", json={"v": 42}, headers=headers)
    assert r.status_code == 202
    result = finished(client, r.json()["run_id"])
    assert result["nodes"]["l"]["output"] == {"message": "got 42"}
    assert anon.post("/api/workflows/hooks/wrong-key", json={}, headers=headers).status_code == 404


def test_schedule_fires_when_due_and_only_once(client):
    body = {
        "name": "Every 5",
        "enabled": True,
        "nodes": [node("t", "trigger.schedule", minutes=5), node("l", "log", message="tick")],
        "edges": [edge("t", "l")],
    }
    wf = client.post("/api/workflows", json=body).json()
    assert wf["schedule_minutes"] == 5 and wf["next_run_at"]
    assert service.fire_due() == 0  # not due yet

    with session_scope() as s:
        row = s.get(Workflow, wf["id"])
        row.next_run_at = utcnow() - timedelta(seconds=1)
        s.add(row)
        s.commit()
    assert service.fire_due() == 1
    assert service.fire_due() == 0
    runs = client.get(f"/api/workflows/{wf['id']}/runs").json()
    assert len(runs) == 1 and runs[0]["trigger"] == "schedule"
    finished(client, runs[0]["id"])

    client.post(f"/api/workflows/{wf['id']}/enabled", json={"enabled": False})
    assert client.get(f"/api/workflows/{wf['id']}").json()["next_run_at"] is None


def test_permissions(client, make_user):
    viewer = make_user(["viewer"])
    body = {"name": "x", "nodes": [node("t", "trigger.manual")], "edges": []}
    assert viewer.post("/api/workflows", json=body).status_code == 403
    wf = client.post("/api/workflows", json=body).json()
    assert viewer.get(f"/api/workflows/{wf['id']}").status_code == 200
    assert viewer.post(f"/api/workflows/{wf['id']}/run").status_code == 403

    # a node can need a permission of its own: running platform actions needs accounts.write
    client.post("/api/roles", json={"name": "wf-only", "permissions": ["workflows.read", "workflows.write"]})
    builder = make_user(["wf-only"])
    accounts = {
        "name": "acc",
        "nodes": [node("t", "trigger.manual"), node("a", "accounts.action", platform="chatgpt", action="check")],
        "edges": [edge("t", "a")],
    }
    r = builder.post("/api/workflows", json=accounts)
    assert r.status_code == 422 and "accounts.write" in r.json()["detail"]
    assert builder.post("/api/workflows", json=body).status_code == 200
    assert client.post("/api/workflows", json=accounts).status_code == 200


def test_duplicate_and_delete(client):
    body = {"name": "Orig", "nodes": [node("t", "trigger.manual")], "edges": []}
    wf = client.post("/api/workflows", json=body).json()
    copy = client.post(f"/api/workflows/{wf['id']}/duplicate").json()
    assert copy["name"] == "Orig (copy)" and copy["nodes"] == wf["nodes"]
    assert client.delete(f"/api/workflows/{wf['id']}").json() == {"ok": True}
    assert client.get(f"/api/workflows/{wf['id']}").status_code == 404
