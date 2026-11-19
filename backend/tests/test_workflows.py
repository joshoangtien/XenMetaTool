import asyncio
import importlib.util
import os
from datetime import timedelta

import httpx
import pytest

from app.db import session_scope, utcnow
from app.modules.workflows import service
from app.modules.workflows.models import Workflow
from app.modules.workflows.nodes import NodeError, _http_error_detail, check_host, compare
from app.modules.workflows.template import render
from tests.conftest import wait_for


def node(id_, type_, **params):
    return {"id": id_, "type": type_, "name": id_, "params": params, "position": {"x": 0, "y": 0}}


def edge(source, target, handle="main"):
    return {"id": f"{source}-{target}-{handle}", "source": source, "target": target, "sourceHandle": handle}


def finished(client, run_id, timeout=10):
    def check():
        r = client.get(f"/api/workflows/runs/{run_id}").json()
        return r if r["run"]["status"] in ("done", "failed", "stopped") else None

    return wait_for(check, timeout=timeout)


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


def test_http_error_detail_prefers_common_fields():
    assert "already" in _http_error_detail({"detail": "Email already registered"})
    assert _http_error_detail({"message": "conflict"}) == "conflict"
    assert _http_error_detail({"error": {"code": 409}}) == '{"code": 409}'
    assert "plain" in _http_error_detail("plain text")
    assert _http_error_detail(None) == ""
    assert _http_error_detail({}) == "{}"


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


# ---- repeats, step logs ----


def test_repeat_runs_the_whole_graph_again_and_logs_each_step(client):
    body = {
        "name": "Repeat",
        "nodes": [
            node("t", "trigger.manual", repeat=3, interval=0),
            node("l", "log", message="pass {{ iteration }}"),
        ],
        "edges": [edge("t", "l")],
    }
    wf = client.post("/api/workflows", json=body).json()
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])
    assert result["run"]["status"] == "done"
    lines = [x["line"] for x in result["logs"]]
    assert [x for x in lines if x.startswith("[l] pass")] == ["[l] pass 1", "[l] pass 2", "[l] pass 3"]
    assert "── Pass 3/3 ──" in lines
    node_lines = [x["line"] for x in result["nodes"]["l"]["logs"]]
    assert node_lines[:3] == ["▶ l", "[l] pass 1", node_lines[2]] and node_lines[2].startswith("✓ l (")
    assert result["nodes"]["l"]["runs"] == 3

    # the Run dialog can override the trigger's setting
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run", json={"repeat": 1}).json()["id"])
    assert len([x for x in result["logs"] if x["line"].startswith("[l] pass")]) == 1


def test_repeat_until_stopped_and_stop_node_ends_it(client):
    body = {
        "name": "Forever",
        "nodes": [
            node("t", "trigger.manual", repeat=0),
            node("check", "flow.if", left="{{ iteration }}", operator="gte", right="4"),
            node("end", "flow.stop", mode="success", message="enough"),
        ],
        "edges": [edge("t", "check"), edge("check", "end", "true")],
    }
    wf = client.post("/api/workflows", json=body).json()
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])
    assert result["run"]["status"] == "done"
    assert result["nodes"]["check"]["runs"] == 4


def test_repeat_can_go_on_after_a_failed_pass(client):
    body = {
        "name": "Flaky",
        "nodes": [
            node("t", "trigger.manual", repeat=3, continue_on_error=True),
            node("check", "flow.if", left="{{ iteration }}", operator="equals", right="2"),
            node("boom", "flow.stop", mode="error", message="bad pass"),
            node("ok", "log", message="fine {{ iteration }}"),
        ],
        "edges": [edge("t", "check"), edge("check", "boom", "true"), edge("check", "ok", "false")],
    }
    wf = client.post("/api/workflows", json=body).json()
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])
    assert result["run"]["status"] == "failed" and "1/3 passes failed" in result["run"]["error"]
    lines = [x["line"] for x in result["logs"]]
    assert "[ok] fine 1" in lines and "[ok] fine 3" in lines


def test_loop_can_count(client):
    body = {
        "name": "Count",
        "nodes": [
            node("t", "trigger.manual"),
            node("each", "flow.loop", mode="count", count=4),
            node("l", "log", message="{{ item }}"),
        ],
        "edges": [edge("t", "each"), edge("each", "l", "item")],
    }
    wf = client.post("/api/workflows", json=body).json()
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])
    assert [x["line"] for x in result["logs"] if x["line"].startswith("[l] ")] == ["[l] 1", "[l] 2", "[l] 3", "[l] 4"]


# ---- browser ----

BROWSER = "/opt/pw-browsers/chromium"


def _engine_browser_ready() -> bool:
    """The workflow engine launches the browser through cloakbrowser, which needs the package and a license."""
    if not os.path.exists(BROWSER):
        return False
    if importlib.util.find_spec("cloakbrowser") is None:
        return False
    return bool(os.environ.get("CLOAKBROWSER_LICENSE_KEY"))


ENGINE_BROWSER = _engine_browser_ready()
PAGE = b"""<!doctype html><title>Form</title>
<input id="name"><button id="go" onclick="greet()">Go</button>
<p id="out"></p><ul><li>a</li><li>b</li></ul>
<script>function greet() { out.textContent = 'Hello ' + document.querySelector('#name').value }</script>"""


@pytest.fixture
def site():
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(PAGE)

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.mark.skipif(not ENGINE_BROWSER, reason="CloakBrowser not set up")
def test_browser_steps_fill_a_form_and_read_the_page(client, site, monkeypatch):
    monkeypatch.setenv("XENMETA_BROWSER_PATH", BROWSER)
    body = {
        "name": "Browser",
        "nodes": [
            node("t", "trigger.manual"),
            node("open", "browser.open", headless=True, url=site),
            node("type", "browser.type", selector="#name", text="{{ trigger.who }}"),
            node("click", "browser.click", selector="text=Go"),
            node("read", "browser.extract", selector="#out"),
            node("list", "browser.extract", selector="li", all=True),
            node("shot", "browser.screenshot"),
        ],
        "edges": [
            edge("t", "open"),
            edge("open", "type"),
            edge("type", "click"),
            edge("click", "read"),
            edge("read", "list"),
            edge("list", "shot"),
        ],
    }
    wf = client.post("/api/workflows", json=body).json()
    run = client.post(f"/api/workflows/{wf['id']}/run", json={"input": {"who": "Ann"}}).json()
    result = finished(client, run["id"])
    assert result["run"]["status"] == "done", result["logs"]
    nodes = result["nodes"]
    assert nodes["open"]["output"]["title"] == "Form"
    assert nodes["read"]["output"] == {"value": "Hello Ann"}
    assert nodes["list"]["output"] == {"values": ["a", "b"], "count": 2}
    shot = nodes["shot"]["output"]["file"]
    r = client.get(f"/api/workflows/runs/{run['id']}/files/{shot}")
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
    assert client.get(f"/api/workflows/runs/{run['id']}/files/..%2Fx.png").status_code == 404
    typed = [x["line"] for x in result["logs"] if x["line"].startswith("[type]")]
    assert not any("Ann" in line for line in typed)  # typed text is never logged: it may be a password


@pytest.mark.skipif(not ENGINE_BROWSER, reason="CloakBrowser not set up")
def test_repeats_keep_the_same_browser_open(client, site, monkeypatch):
    monkeypatch.setenv("XENMETA_BROWSER_PATH", BROWSER)
    body = {
        "name": "Browser repeat",
        "nodes": [
            node("t", "trigger.manual", repeat=3),
            node("open", "browser.open", headless=True, url=site),
            node("type", "browser.type", selector="#name", text="pass {{ iteration }}"),
            node("read", "browser.extract", selector="#name", attribute="value"),
        ],
        "edges": [edge("t", "open"), edge("open", "type"), edge("type", "read")],
    }
    wf = client.post("/api/workflows", json=body).json()
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])
    assert result["run"]["status"] == "done", result["logs"]
    assert result["nodes"]["read"]["output"] == {"value": "pass 3"}
    assert len([x for x in result["logs"] if "Browser opened" in x["line"]]) == 1


def test_browser_steps_need_their_permission(client, make_user):
    client.post("/api/roles", json={"name": "wf-nobrowser", "permissions": ["workflows.read", "workflows.write"]})
    builder = make_user(["wf-nobrowser"])
    body = {"name": "b", "nodes": [node("t", "trigger.manual"), node("o", "browser.open")], "edges": [edge("t", "o")]}
    r = builder.post("/api/workflows", json=body)
    assert r.status_code == 422 and "workflows.browser" in r.json()["detail"]


# ---- the full "fill a form again and again" scenario ----

SCENARIO = {
    "/": b"""<!doctype html><meta charset="utf-8"><title>Start</title>
<a id="start" href="/form"><button>Bat dau</button></a>""",
    "/form": b"""<!doctype html><meta charset="utf-8"><title>Form</title><div id="app">Loading...</div>
<script>
setTimeout(() => {
  app.innerHTML = `<form id="f" onsubmit="return false">
    <input id="email"><input id="name"><input id="phone"><input id="age">
    <button id="next">Next</button></form><div id="step2"></div><div id="result"></div>`;
  next.onclick = () => {
    step2.textContent = 'Loading data...';
    setTimeout(() => {
      step2.innerHTML = '<button id="confirm">Confirm</button>';
      document.getElementById('confirm').onclick = () => {
        const ok = Number(age.value) >= 50 && email.value.includes('@');
        result.innerHTML = ok ? '<p class="success">Saved!</p>' : '<p class="error">Age must be at least 50</p>';
      };
    }, 300);
  };
}, 300);
</script>""",
}


@pytest.fixture
def scenario_site():
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = SCENARIO.get(self.path.split("?")[0])
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.mark.skipif(not ENGINE_BROWSER, reason="CloakBrowser not set up")
def test_fill_form_repeatedly_saving_successes_and_reporting_failures(client, scenario_site, monkeypatch):
    monkeypatch.setenv("XENMETA_BROWSER_PATH", BROWSER)
    fill = [
        {"key": "#email", "value": "{{ nodes.data.email }}"},
        {"key": "#name", "value": "{{ nodes.data.name }}"},
        {"key": "#phone", "value": "{{ nodes.data.phone }}"},
        {"key": "#age", "value": "{{ nodes.data.age }}"},
    ]
    body = {
        "name": "Sign-ups",
        "nodes": [
            node("t", "trigger.manual", repeat=6),
            node(
                "data",
                "data.random",
                fields=[
                    {"key": "email", "kind": "email", "option": "example.com"},
                    {"key": "name", "kind": "name"},
                    {"key": "phone", "kind": "phone"},
                    {"key": "age", "kind": "number", "option": "1-100"},
                ],
            ),
            node("open", "browser.open", headless=True),
            node("go", "browser.goto", url=scenario_site),  # 1) the url, loaded
            node("start", "browser.click", selector="#start"),  # 2) click
            node("form", "browser.wait", selector="#f"),  # 3) the next screen rendered
            node("fill", "browser.fill", fields=fill, submit="#next"),  # 4) 4 inputs, then click
            node("confirm", "browser.click", selector="#confirm"),  # 5) waits for the data, clicks
            node("check", "browser.check", success=".success", failure=".error"),  # 6) success or not
            node("save", "data.save", fields=[*fill_keys(), {"key": "result", "value": "{{ nodes.check.text }}"}]),
            node("close_ok", "browser.close"),  # 7) close and keep what was entered
            node("close_bad", "browser.close"),
            node("report", "notify", title="Failed: {{ nodes.check.text }}", level="error"),  # 8) close, show error
        ],
        "edges": [
            edge("t", "data"),
            edge("data", "open"),
            edge("open", "go"),
            edge("go", "start"),
            edge("start", "form"),
            edge("form", "fill"),
            edge("fill", "confirm"),
            edge("confirm", "check"),
            edge("check", "save", "success"),
            edge("save", "close_ok"),
            edge("check", "close_bad", "failure"),
            edge("close_bad", "report"),
        ],
    }
    wf = client.post("/api/workflows", json=body).json()
    assert "id" in wf, wf
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"], timeout=90)
    assert result["run"]["status"] == "done", "\n".join(x["line"] for x in result["logs"][-12:])

    nodes = result["nodes"]
    succeeded = nodes.get("save", {}).get("runs", 0)
    failed = nodes.get("report", {}).get("runs", 0)
    assert succeeded + failed == 6 and nodes["check"]["runs"] == 6

    records = client.get(f"/api/workflows/{wf['id']}/records").json()
    assert records["total"] == succeeded
    assert records["columns"] == ["email", "name", "phone", "age", "result"]
    for row in records["rows"]:
        assert row["data"]["age"] >= 50 and row["data"]["result"] == "Saved!"
    emails = [r["data"]["email"] for r in records["rows"]]
    assert len(set(emails)) == len(emails)  # a fresh random value every pass

    csv_text = client.get(f"/api/workflows/{wf['id']}/records.csv").content.decode("utf-8-sig")
    assert csv_text.splitlines()[0] == "#,saved_at,run_id,email,name,phone,age,result"
    assert len(csv_text.splitlines()) == succeeded + 1
    assert client.delete(f"/api/workflows/{wf['id']}/records").json() == {"deleted": succeeded}


def fill_keys():
    return [{"key": k, "value": f"{{{{ nodes.data.{k} }}}}"} for k in ("email", "name", "phone", "age")]


def test_export_handles_unicode_name_and_txt(client):
    body = {
        "name": "Đăng ký Cloud Mail — lặp",  # a Vietnamese name used in the download filename
        "nodes": [
            node("t", "trigger.manual"),
            node(
                "s",
                "data.save",
                fields=[
                    {"key": "email", "value": "a@x.io"},
                    {"key": "password", "value": "p1"},
                    {"key": "note", "value": "ok"},
                ],
            ),
        ],
        "edges": [edge("t", "s")],
    }
    wf = client.post("/api/workflows", json=body).json()
    finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])

    # CSV: no longer 500s on the non-latin-1 filename, and the header carries a UTF-8 name
    r = client.get(f"/api/workflows/{wf['id']}/records.csv")
    assert r.status_code == 200
    assert "filename*=UTF-8''" in r.headers["content-disposition"]

    # TXT: chosen columns joined by | (email|password), one row per line
    r = client.get(f"/api/workflows/{wf['id']}/records.txt", params={"cols": "email,password"})
    assert r.status_code == 200
    assert r.text.strip() == "a@x.io|p1"
    # default = all saved columns
    assert client.get(f"/api/workflows/{wf['id']}/records.txt").text.strip() == "a@x.io|p1|ok"


def test_mail_create_and_wait_for_code(client, monkeypatch):
    """mail.create → mail.wait returns the verification code for that mailbox."""
    import importlib
    import itertools
    from collections import defaultdict
    from datetime import UTC, datetime

    from app.modules.mail import service as mail_service
    from app.modules.mail.providers import ProviderMessage, ProviderSession
    from app.modules.mail.providers.guerrilla import DOMAINS

    mail_router = importlib.import_module("app.modules.mail.router")

    class FakeProvider:
        name = "guerrilla"
        domains = DOMAINS

        def __init__(self) -> None:
            self.inboxes: dict[str, list[ProviderMessage]] = defaultdict(list)
            self.ids = itertools.count(100)
            self.n = itertools.count(1)

        async def create(self, local_part=None):
            n = next(self.n)
            return ProviderSession(f"{local_part or f'rand{n}'}@guerrillamailblock.com", f"sid-{n}")

        async def check(self, sid, local_part, seq):
            return [m for m in self.inboxes[local_part] if int(m.id) > seq], sid

        async def fetch(self, sid, message_id):
            return next(m for msgs in self.inboxes.values() for m in msgs if m.id == message_id)

        async def forget(self, sid, address):
            pass

        def deliver(self, local, subject, body, sender="noreply@service.example"):
            mid = str(next(self.ids))
            self.inboxes[local].append(
                ProviderMessage(mid, sender, subject, body[:50], datetime.now(UTC), body)
            )
            return mid

    fake = FakeProvider()
    monkeypatch.setattr(mail_service, "get_provider", lambda name="guerrilla": fake)
    monkeypatch.setattr(mail_router, "get_provider", lambda name="guerrilla": fake)
    monkeypatch.setattr(mail_service, "MIN_CHECK_INTERVAL", mail_service.timedelta(0))

    # deliver after create so mail.wait can poll it in
    original_create = mail_service.create

    async def create_then_deliver(owner, local_part, domain):
        box = await original_create(owner, local_part, domain)
        fake.deliver(box.local_part, "Your verification code", "<p>Use <b>482913</b></p>", sender="otp@app.test")
        return box

    monkeypatch.setattr(mail_service, "create", create_then_deliver)

    body = {
        "name": "Temp mail signup",
        "nodes": [
            node("t", "trigger.manual"),
            node("mail", "mail.create", mode="prefix", prefix="xen", domain="sharklasers.com"),
            node(
                "code",
                "mail.wait",
                address="{{ nodes.mail.email }}",
                sender_contains="otp@app.test",
                subject_contains="verification",
                require_code=True,
                timeout=15,
            ),
        ],
        "edges": [edge("t", "mail"), edge("mail", "code")],
    }
    wf = client.post("/api/workflows", json=body).json()
    assert "id" in wf, wf
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"], timeout=20)
    assert result["run"]["status"] == "done", result["logs"]
    out = result["nodes"]["mail"]["output"]
    assert out["email"].startswith("xen") and out["email"].endswith("@sharklasers.com")
    assert result["nodes"]["code"]["output"]["code"] == "482913"


def test_random_values_and_csv_formula_guard(client):
    from app.modules.workflows.nodes import random_value

    assert len(random_value("text", "12")) == 12
    assert 5 <= random_value("number", "5-7") <= 7
    assert random_value("email", "@x.io").endswith("@x.io")
    pw = random_value("password", "16")
    assert len(pw) == 16 and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw)
    assert random_value("pick", "a, b") in ("a", "b")
    assert random_value("text", "") != random_value("text", "")
    assert " " in random_value("name", "", style="meaningful", join="spaced")


def test_data_set_resolves_value_source(client):
    """KeyValue values with mode=random|custom are resolved before the node runs."""
    body = {
        "name": "VS set",
        "nodes": [
            node("t", "trigger.manual"),
            node(
                "s",
                "data.set",
                fields=[
                    {"key": "q", "value": {"mode": "custom", "value": "hello"}},
                    {"key": "n", "value": {"mode": "random", "kind": "number", "option": "7-7"}},
                ],
            ),
        ],
        "edges": [edge("t", "s")],
    }
    wf = client.post("/api/workflows", json=body).json()
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])
    assert result["run"]["status"] == "done", result["logs"]
    assert result["nodes"]["s"]["output"] == {"q": "hello", "n": 7}

    body = {
        "name": "Save",
        "nodes": [node("t", "trigger.manual"), node("s", "data.save", fields=[{"key": "v", "value": "=1+1"}])],
        "edges": [edge("t", "s")],
    }
    wf = client.post("/api/workflows", json=body).json()
    finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"])
    csv_text = client.get(f"/api/workflows/{wf['id']}/records.csv").content.decode("utf-8-sig")
    assert csv_text.splitlines()[1].endswith(",'=1+1")  # not run as a formula in a spreadsheet


@pytest.mark.skipif(not ENGINE_BROWSER, reason="CloakBrowser not set up")
def test_browser_wait_filled_waits_for_a_value(client, monkeypatch):
    import http.server
    import threading

    page = b"""<!doctype html><meta charset="utf-8"><title>T</title><input id="tok" value="">
    <script>setTimeout(() => { document.getElementById('tok').value = 'abc123'; }, 800);</script>"""

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("XENMETA_BROWSER_PATH", BROWSER)
    body = {
        "name": "Wait filled",
        "nodes": [
            node("t", "trigger.manual"),
            node("open", "browser.open", headless=True, url=f"http://127.0.0.1:{srv.server_port}/"),
            node("wait", "browser.wait", selector="#tok", state="filled", timeout=10),
            node("read", "browser.extract", selector="#tok", attribute="value"),
        ],
        "edges": [edge("t", "open"), edge("open", "wait"), edge("wait", "read")],
    }
    wf = client.post("/api/workflows", json=body).json()
    result = finished(client, client.post(f"/api/workflows/{wf['id']}/run").json()["id"], timeout=30)
    assert result["run"]["status"] == "done", result["logs"]
    assert result["nodes"]["read"]["output"] == {"value": "abc123"}
    srv.shutdown()


@pytest.mark.skipif(not __import__("os").path.exists(BROWSER), reason="no Chromium on this machine")
def test_toast_observer_captures_transient_messages():
    """The toast watcher must catch a message that appears and disappears before it's read."""
    import asyncio

    from playwright.async_api import async_playwright

    from app.modules.workflows.browser import _TOAST_READ, _TOAST_WATCH

    html = """<!doctype html><meta charset=utf-8><button id=go onclick="fire()">Save</button>
    <script>function fire(){const d=document.createElement('div');d.className='el-message el-message--success';
    d.textContent='Saved OK';document.body.appendChild(d);setTimeout(()=>d.remove(),300);}</script>"""

    async def run() -> list[str]:
        async with async_playwright() as pw:
            b = await pw.chromium.launch(executable_path=BROWSER, headless=True)
            pg = await b.new_page()
            await pg.set_content(html)
            await pg.evaluate(_TOAST_WATCH, ".el-message, .el-notification")
            await pg.click("#go")
            await asyncio.sleep(0.8)  # the toast is gone by now
            captured = await pg.evaluate(_TOAST_READ)
            empty = await pg.evaluate(_TOAST_READ)  # buffer cleared after a read
            await b.close()
            return [captured, empty]

    captured, empty = asyncio.run(run())
    assert captured == ["Saved OK"]
    assert empty == []
