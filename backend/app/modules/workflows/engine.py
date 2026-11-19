"""Runs a workflow graph inside a task (`workflows.run`), so it gets the queue, logs, stop and realtime for free.

From the trigger node, each node runs and then the nodes connected to the handle it chose (`main`, `true`/`false`,
`item`/`done`, or `error`). A node reached twice (two branches joining) runs twice, as in n8n. `flow.loop` runs its
`item` branch once per item with `{{ item }}` / `{{ index }}` set, then its `done` branch.

Repeats: the trigger's `repeat` runs the whole graph again (0 = until stopped), `interval` seconds apart, with
`{{ iteration }}` counting from 1. A `flow.stop` in success mode ends every repeat, not just the current pass. The
browser stays open across passes.

While it runs, each step's start, end and own lines are logged and announced as `workflows.log` (with the node id),
and what each node returned is kept in the task's `state["nodes"]` and announced as `workflows.run`.
"""

import asyncio
import json
import time
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.db import session_scope, utcnow
from app.modules.tasks.runner import JobContext, JobSpec
from app.modules.workflows.models import Workflow, WorkflowRun
from app.modules.workflows.nodes import NODE_TYPES, NodeContext, NodeError, RepeatParams, StopRun
from app.modules.workflows.template import render
from app.services.events import get_bus
from app.services.value_source import resolve_tree

JOB = "workflows.run"
MAX_STEPS = 5000  # per pass
MAX_OUTPUT = 20_000  # characters of a node's output kept for the run view
NODE_LOG_LINES = 200  # lines kept per node for the step view


class RunParams(BaseModel):
    workflow_id: str
    input: Any = Field(default_factory=dict)
    # override the trigger's repeat settings for this run (the Run dialog)
    repeat: int | None = Field(default=None, ge=0, le=1_000_000)
    interval: float | None = Field(default=None, ge=0, le=86_400)
    continue_on_error: bool | None = None
    # stop after this node succeeds; if it isn't reachable from the trigger, run only that node
    until_node: str | None = Field(default=None, max_length=64)


class WorkflowFailed(Exception):
    category = "platform"
    transient = False


def preview(value: Any) -> Any:
    """Outputs can be large (a whole HTTP body): keep a bounded copy for display."""
    text = json.dumps(value, ensure_ascii=False, default=str)
    if len(text) <= MAX_OUTPUT:
        return json.loads(text)
    return {"_truncated": True, "preview": text[:MAX_OUTPUT]}


class Execution:
    def __init__(self, ctx: JobContext, wf: Workflow, p: RunParams) -> None:
        self.ctx = ctx
        self.workflow_id = wf.id
        self.owner = wf.created_by
        self.nodes = {n["id"]: n for n in wf.nodes}
        self.edges: dict[tuple[str, str], list[str]] = {}
        for e in wf.edges:
            self.edges.setdefault((e["source"], e.get("sourceHandle") or "main"), []).append(e["target"])
        self.trigger = next(n for n in self.nodes.values() if NODE_TYPES[n["type"]].trigger)
        try:
            settings = RepeatParams.model_validate({k: v for k, v in (self.trigger.get("params") or {}).items()})
        except ValidationError:
            settings = RepeatParams()
        self.repeat = p.repeat if p.repeat is not None else settings.repeat
        self.interval = p.interval if p.interval is not None else settings.interval
        self.keep_going = p.continue_on_error if p.continue_on_error is not None else settings.continue_on_error
        self.input = p.input
        self.until_node = p.until_node
        if self.until_node:
            self.repeat = 1  # a test-to-here run is always a single pass
        self.steps = 0
        self.iteration = 0
        self.report: dict[str, dict] = {}
        self._browser: Any = None

    def _reachable_from_trigger(self, target: str) -> bool:
        if target == self.trigger["id"]:
            return True
        seen: set[str] = set()
        stack = [self.trigger["id"]]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            handles = ("main", "true", "false", "item", "done", "error", "success", "failure")
            for h in handles:
                for n in self.edges.get((cur, h), []):
                    if n == target:
                        return True
                    stack.append(n)
        return False

    # ---- reporting ----

    def _announce(self) -> None:
        get_bus().publish("workflows.run", {"workflow_id": self.workflow_id, "run_id": self.ctx.task_id})

    def _save(self) -> None:
        self.ctx.state["nodes"] = self.report
        self.ctx.state["iteration"] = self.iteration
        self.ctx.state["repeat"] = self.repeat
        self.ctx.save_state()

    def _progress(self) -> None:
        done = sum(1 for r in self.report.values() if r.get("status") != "running")
        within = done / max(1, len(self.nodes))
        if self.repeat == 1:
            value = within * 100
        elif self.repeat == 0:
            value = within * 100  # endless: show the current pass
        else:
            value = (self.iteration - 1 + within) * 100 / self.repeat
        self.ctx.progress(min(99, int(value)))

    def _record(self, node_id: str, **fields: Any) -> None:
        entry = self.report.setdefault(node_id, {"runs": 0, "logs": []})
        entry.update(fields)
        self._save()
        self._progress()
        self._announce()

    def log(self, line: str, node_id: str | None = None) -> None:
        """A line in the run's log, live on `workflows.log`; with a node, also kept on that node."""
        seq = self.ctx.log(line)
        if node_id:
            lines = self.report.setdefault(node_id, {"runs": 0, "logs": []}).setdefault("logs", [])
            lines.append({"seq": seq, "line": line})
            del lines[:-NODE_LOG_LINES]
        get_bus().publish(
            "workflows.log",
            {"workflow_id": self.workflow_id, "run_id": self.ctx.task_id, "node_id": node_id, "seq": seq, "line": line},
        )

    def browser(self) -> Any:
        if self._browser is None:
            from app.modules.workflows.browser import BrowserSession

            self._browser = BrowserSession(self.workflow_id, self.owner)
        return self._browser

    # ---- running ----

    async def run(self) -> None:
        failures = 0
        try:
            while self.repeat == 0 or self.iteration < self.repeat:
                self.iteration += 1
                self.steps = 0
                if self.repeat != 1:
                    total = "∞" if self.repeat == 0 else self.repeat
                    self.log(f"── Pass {self.iteration}/{total} ──")
                self._save()
                scope: dict[str, Any] = {
                    "trigger": self.input,
                    "nodes": {},
                    "now": utcnow().isoformat(),
                    "iteration": self.iteration,
                }
                try:
                    if self.until_node and self.until_node not in self.nodes:
                        raise WorkflowFailed(f"Unknown node {self.until_node}")
                    if self.until_node and not self._reachable_from_trigger(self.until_node):
                        self.log(f"Testing node {self.until_node} alone (not connected from trigger)")
                        await self._visit(self.until_node, scope)
                    else:
                        await self._visit(self.trigger["id"], scope)
                except StopRun:
                    return
                except Exception as e:  # noqa: BLE001 — with continue_on_error, any failure ends only this pass
                    if not self.keep_going or self.repeat == 1:
                        raise
                    failures += 1
                    self.log(f"Pass {self.iteration} failed, going on: {str(e)[:300]}")
                if self.repeat == 0 or self.iteration < self.repeat:
                    if self.interval:
                        self.log(f"Next pass in {self.interval:g}s")
                        await asyncio.sleep(self.interval)
                    else:
                        await asyncio.sleep(0)  # let a stop request in between passes
            if failures:
                raise WorkflowFailed(f"{failures}/{self.iteration} passes failed")
        finally:
            if self._browser is not None:
                await self._browser.close()

    async def _visit(self, node_id: str, scope: dict) -> None:
        node = self.nodes[node_id]
        spec = NODE_TYPES[node["type"]]
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise WorkflowFailed(f"Stopped after {MAX_STEPS} steps")
        label = node.get("name") or node_id
        runs = self.report.get(node_id, {}).get("runs", 0) + 1
        self._record(node_id, status="running", runs=runs, error=None)
        if not spec.trigger:
            self.log(f"▶ {label}", node_id)
        started = time.monotonic()

        branch, output = "main", None
        try:
            if spec.trigger:
                output = scope["trigger"]
            else:
                # random/custom ValueSource objects → concrete values, then {{ placeholders }}
                raw = render(resolve_tree(node.get("params") or {}), scope)
                try:
                    params = spec.params.model_validate(raw)
                except ValidationError as e:
                    first = e.errors(include_url=False)[0]
                    where = ".".join(str(x) for x in first["loc"]) or "params"
                    raise NodeError(f"{where}: {first['msg']}") from None
                ctx = NodeContext(
                    node_id=node_id,
                    owner=self.owner,
                    log=lambda line: self.log(f"[{label}] {line}", node_id),
                    run_id=self.ctx.task_id,
                    workflow_id=self.workflow_id,
                    browser=self.browser,
                )
                result = await spec.run(ctx, params)
                output, branch = result.output, result.branch
        except StopRun:
            self._record(node_id, status="done", ms=int((time.monotonic() - started) * 1000))
            self.log(f"■ {label}: stopping the run", node_id)
            raise
        except Exception as e:
            message = str(e) if isinstance(e, NodeError | WorkflowFailed) else f"{type(e).__name__}: {e}"
            message = message[:1000] or type(e).__name__
            ms = int((time.monotonic() - started) * 1000)
            failed_out = preview(e.output) if isinstance(e, NodeError) and e.output is not None else None
            on_error = node.get("onError") or "stop"
            if on_error == "stop" or isinstance(e, WorkflowFailed):
                self.log(f"ERROR: ✗ {label} ({ms}ms): {message}", node_id)
                self._record(node_id, status="failed", error=message, ms=ms, **({"output": failed_out} if failed_out is not None else {}))
                if isinstance(e, NodeError | WorkflowFailed):
                    raise WorkflowFailed(f"{label}: {message}") from e
                raise
            self.log(f"✗ {label} ({ms}ms), continuing: {message}", node_id)
            output = failed_out if failed_out is not None else {"error": message}
            self._record(node_id, status="failed", error=message, ms=ms, output=preview(output))
            branch = "error" if on_error == "branch" else "main"
            scope["nodes"][node_id] = output
        else:
            scope["nodes"][node_id] = output
            ms = int((time.monotonic() - started) * 1000)
            if not spec.trigger:
                self.log(f"✓ {label} ({ms}ms)", node_id)
            shown = {"count": output.get("count")} if node["type"] == "flow.loop" else output
            self._record(node_id, status="done", output=preview(shown), ms=ms)
            if self.until_node and node_id == self.until_node:
                self.log(f"■ stopped at {label}", node_id)
                raise StopRun()

        if node["type"] == "flow.loop" and branch == "main":
            items = output["items"]
            for i, item in enumerate(items):
                inner = {**scope, "item": item, "index": i}
                for target in self.edges.get((node_id, "item"), []):
                    await self._visit(target, inner)
            branch = "done"
            if self.until_node and node_id == self.until_node:
                self.log(f"■ stopped at {label}", node_id)
                raise StopRun()
        for target in self.edges.get((node_id, branch), []):
            await self._visit(target, scope)


async def run_workflow(ctx: JobContext) -> None:
    p: RunParams = ctx.params
    with session_scope() as s:
        wf = s.get(Workflow, p.workflow_id)
        if wf is None:
            raise WorkflowFailed("The workflow was deleted")
        s.expunge(wf)
    ctx.log(f"Workflow: {wf.name}")
    ctx.state = {"nodes": {}}
    status = "failed"
    try:
        await Execution(ctx, wf, p).run()
        status = "done"
    except asyncio.CancelledError:
        status = "stopped"
        raise
    finally:
        with session_scope() as s:
            row = s.get(Workflow, wf.id)
            if row is not None:
                row.last_status, row.last_run_at = status, utcnow()
                s.add(row)
                s.commit()
        get_bus().publish("workflows.changed", {"id": wf.id})
        get_bus().publish("workflows.run", {"workflow_id": wf.id, "run_id": ctx.task_id})


def link_run(task_id: str, workflow_id: str, trigger: str) -> None:
    with session_scope() as s:
        s.add(WorkflowRun(id=task_id, workflow_id=workflow_id, trigger=trigger))
        s.commit()


JOBS = {JOB: JobSpec(run=run_workflow, params=RunParams, public=False)}
