"""Runs a workflow graph inside a task (`workflows.run`), so it gets the queue, logs, stop and realtime for free.

From the trigger node, each node runs and then the nodes connected to the handle it chose (`main`, `true`/`false`,
`item`/`done`, or `error`). A node reached twice (two branches joining) runs twice, as in n8n. `flow.loop` runs its
`item` branch once per item with `{{ item }}` / `{{ index }}` set, then its `done` branch.

What each node did is kept in the task's `state["nodes"]` and announced as `workflows.run`, so the editor can paint
the graph while it runs.
"""

import asyncio
import json
import time
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.db import session_scope, utcnow
from app.modules.tasks.runner import JobContext, JobSpec
from app.modules.workflows.models import Workflow, WorkflowRun
from app.modules.workflows.nodes import NODE_TYPES, NodeContext, NodeError, StopRun
from app.modules.workflows.template import render
from app.services.events import get_bus

JOB = "workflows.run"
MAX_STEPS = 5000
MAX_OUTPUT = 20_000  # characters of a node's output kept for the run view


class RunParams(BaseModel):
    workflow_id: str
    input: Any = Field(default_factory=dict)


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
    def __init__(self, ctx: JobContext, wf: Workflow, data: Any) -> None:
        self.ctx = ctx
        self.workflow_id = wf.id
        self.owner = wf.created_by
        self.nodes = {n["id"]: n for n in wf.nodes}
        self.edges: dict[tuple[str, str], list[str]] = {}
        for e in wf.edges:
            self.edges.setdefault((e["source"], e.get("sourceHandle") or "main"), []).append(e["target"])
        self.scope: dict[str, Any] = {"trigger": data, "nodes": {}, "now": utcnow().isoformat()}
        self.steps = 0
        self.report: dict[str, dict] = {}

    def _record(self, node_id: str, **fields: Any) -> None:
        entry = self.report.setdefault(node_id, {"runs": 0})
        entry.update(fields)
        self.ctx.state["nodes"] = self.report
        self.ctx.save_state()
        self.ctx.progress(min(99, len(self.report) * 100 // max(1, len(self.nodes))))
        get_bus().publish("workflows.run", {"workflow_id": self.workflow_id, "run_id": self.ctx.task_id})

    async def run(self) -> None:
        trigger = next(n for n in self.nodes.values() if NODE_TYPES[n["type"]].trigger)
        try:
            await self._visit(trigger["id"], self.scope)
        except StopRun:
            pass

    async def _visit(self, node_id: str, scope: dict) -> None:
        node = self.nodes[node_id]
        spec = NODE_TYPES[node["type"]]
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise WorkflowFailed(f"Stopped after {MAX_STEPS} steps")
        label = node.get("name") or node_id
        runs = self.report.get(node_id, {}).get("runs", 0) + 1
        self._record(node_id, status="running", runs=runs, error=None)
        started = time.monotonic()

        branch, output = "main", None
        try:
            if spec.trigger:
                output = scope["trigger"]
            else:
                raw = render(node.get("params") or {}, scope)
                try:
                    params = spec.params.model_validate(raw)
                except ValidationError as e:
                    first = e.errors(include_url=False)[0]
                    where = ".".join(str(x) for x in first["loc"]) or "params"
                    raise NodeError(f"{where}: {first['msg']}") from None
                ctx = NodeContext(node_id=node_id, owner=self.owner, log=lambda line: self.ctx.log(f"[{label}] {line}"))
                result = await spec.run(ctx, params)
                output, branch = result.output, result.branch
        except StopRun:
            self._record(node_id, status="done", ms=int((time.monotonic() - started) * 1000))
            raise
        except Exception as e:
            message = str(e) if isinstance(e, NodeError | WorkflowFailed) else f"{type(e).__name__}: {e}"
            message = message[:1000] or type(e).__name__
            ms = int((time.monotonic() - started) * 1000)
            self._record(node_id, status="failed", error=message, ms=ms)
            on_error = node.get("onError") or "stop"
            if on_error == "stop" or isinstance(e, WorkflowFailed):
                self.ctx.log(f"ERROR: [{label}] {message}")
                if isinstance(e, NodeError | WorkflowFailed):
                    raise WorkflowFailed(f"{label}: {message}") from e
                raise
            self.ctx.log(f"[{label}] failed, continuing: {message}")
            output = {"error": message}
            branch = "error" if on_error == "branch" else "main"
            scope["nodes"][node_id] = output
        else:
            scope["nodes"][node_id] = output
            ms = int((time.monotonic() - started) * 1000)
            shown = {"count": output.get("count")} if node["type"] == "flow.loop" else output
            self._record(node_id, status="done", output=preview(shown), ms=ms)

        if node["type"] == "flow.loop" and branch == "main":
            items = output["items"]
            for i, item in enumerate(items):
                inner = {**scope, "item": item, "index": i}
                for target in self.edges.get((node_id, "item"), []):
                    await self._visit(target, inner)
            branch = "done"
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
        await Execution(ctx, wf, p.input).run()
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
