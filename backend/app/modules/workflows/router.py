import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from app.db import get_session, session_scope
from app.modules.auth.principal import Principal, require_permission
from app.modules.tasks.models import Task, task_view
from app.modules.tasks.runner import runner
from app.modules.workflows import service
from app.modules.workflows.browser import FILE, files_dir
from app.modules.workflows.models import Workflow, WorkflowRun
from app.modules.workflows.service import WorkflowIn
from app.services import ratelimit

router = APIRouter(prefix="/workflows", tags=["workflows"])
public = APIRouter(prefix="/workflows/hooks", tags=["workflows"])

READ = [Depends(require_permission("workflows.read"))]
MAX_WEBHOOK_BODY = 1024 * 1024


def summary(wf: Workflow) -> dict:
    return wf.model_dump(mode="json", exclude={"nodes", "edges"}) | {"node_count": len(wf.nodes)}


def detail(wf: Workflow) -> dict:
    return wf.model_dump(mode="json")


def _get(s: Session, workflow_id: str) -> Workflow:
    wf = s.get(Workflow, workflow_id)
    if wf is None:
        raise HTTPException(404, "Workflow not found")
    return wf


class RunIn(BaseModel):
    input: dict | list | str | int | float | bool | None = Field(default_factory=dict)
    # None = the trigger's own settings
    repeat: int | None = Field(default=None, ge=0, le=1_000_000)
    interval: float | None = Field(default=None, ge=0, le=86_400)
    continue_on_error: bool | None = None


class EnabledIn(BaseModel):
    enabled: bool


@router.get("", dependencies=READ)
def list_workflows(s: Session = Depends(get_session)) -> list[dict]:
    return [summary(w) for w in s.exec(select(Workflow).order_by(col(Workflow.updated_at).desc())).all()]


@router.post("")
def create_workflow(
    body: WorkflowIn, p: Principal = Depends(require_permission("workflows.write")), s: Session = Depends(get_session)
) -> dict:
    return detail(service.create(s, body, p.can, p.user_id))


@router.get("/runs/{run_id}", dependencies=READ)
def get_run(run_id: str, s: Session = Depends(get_session)) -> dict:
    link = s.get(WorkflowRun, run_id)
    task = s.get(Task, run_id)
    if link is None or task is None:
        raise HTTPException(404, "Run not found")
    return {
        "run": task_view(task) | {"workflow_id": link.workflow_id, "trigger": link.trigger},
        "nodes": (task.state or {}).get("nodes", {}),
        "iteration": (task.state or {}).get("iteration", 0),
        "repeat": (task.state or {}).get("repeat", 1),
        "logs": runner.history(run_id, limit=2000),
    }


@router.get("/{workflow_id}", dependencies=READ)
def get_workflow(workflow_id: str, s: Session = Depends(get_session)) -> dict:
    return detail(_get(s, workflow_id))


@router.put("/{workflow_id}")
def save_workflow(
    workflow_id: str,
    body: WorkflowIn,
    p: Principal = Depends(require_permission("workflows.write")),
    s: Session = Depends(get_session),
) -> dict:
    return detail(service.save(s, _get(s, workflow_id), body, p.can, p.user_id))


@router.post("/{workflow_id}/enabled", dependencies=[Depends(require_permission("workflows.write"))])
def set_enabled(workflow_id: str, body: EnabledIn, s: Session = Depends(get_session)) -> dict:
    return summary(service.set_enabled(s, _get(s, workflow_id), body.enabled))


@router.post("/{workflow_id}/duplicate")
def duplicate(
    workflow_id: str, p: Principal = Depends(require_permission("workflows.write")), s: Session = Depends(get_session)
) -> dict:
    wf = _get(s, workflow_id)
    body = WorkflowIn(name=f"{wf.name} (copy)"[:200], description=wf.description, nodes=wf.nodes, edges=wf.edges)
    return detail(service.create(s, body, p.can, p.user_id))


@router.delete("/{workflow_id}", dependencies=[Depends(require_permission("workflows.write"))])
def delete_workflow(workflow_id: str, s: Session = Depends(get_session)) -> dict[str, bool]:
    service.delete(s, _get(s, workflow_id))
    return {"ok": True}


@router.post("/{workflow_id}/run")
def run_workflow(
    workflow_id: str,
    body: RunIn | None = None,
    p: Principal = Depends(require_permission("workflows.run")),
    s: Session = Depends(get_session),
) -> dict:
    wf = _get(s, workflow_id)
    body = body or RunIn()
    task = service.start_run(
        wf,
        body.input,
        "manual",
        p.user_id,
        repeat=body.repeat,
        interval=body.interval,
        continue_on_error=body.continue_on_error,
    )
    return task_view(task)


@router.get("/runs/{run_id}/files/{name}", dependencies=READ)
def run_file(run_id: str, name: str, s: Session = Depends(get_session)) -> FileResponse:
    """A screenshot taken by a browser step."""
    if s.get(WorkflowRun, run_id) is None or not FILE.match(name):
        raise HTTPException(404, "File not found")
    path = files_dir(run_id) / name
    if not path.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{workflow_id}/runs", dependencies=READ)
def list_runs(workflow_id: str, limit: int = Query(30, ge=1, le=200), s: Session = Depends(get_session)) -> list[dict]:
    _get(s, workflow_id)
    return [task_view(t) | {"trigger": r.trigger} for r, t in service.runs(s, workflow_id, limit)]


@public.post("/{key}", status_code=202)
async def webhook(key: str, request: Request) -> dict:
    """Starts a workflow whose trigger is a webhook. The key in the URL is the only credential: keep it secret."""
    ratelimit.enforce(f"wf-hook:{key[:64]}", 60, 60)
    ratelimit.enforce(f"wf-hook-ip:{ratelimit.client_ip(request)}", 300, 60)
    raw = await request.body()
    if len(raw) > MAX_WEBHOOK_BODY:
        raise HTTPException(413, "Body too large")
    data: object
    if "json" in request.headers.get("content-type", ""):
        try:
            data = json.loads(raw or b"null")
        except ValueError:
            raise HTTPException(400, "Body is not valid JSON") from None
    elif "form" in request.headers.get("content-type", ""):
        data = {k: v if isinstance(v, str) else "" for k, v in (await request.form()).items()}  # files: dropped
    else:
        data = raw.decode("utf-8", errors="replace")
    payload = {"body": data, "query": dict(request.query_params), "method": "POST"}

    with session_scope() as s:
        wf = service.by_webhook_key(s, key)
        if wf is None or not wf.enabled:
            raise HTTPException(404, "Not found")
        task = service.start_run(wf, payload, "webhook", wf.created_by)
    return {"run_id": task.id}
