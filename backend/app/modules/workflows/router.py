import csv
import io
import json
import re
import unicodedata
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, col, delete, func, select

from app.db import get_session, session_scope
from app.modules.auth.principal import Principal, require_permission
from app.modules.tasks.models import Task, task_view
from app.modules.tasks.runner import runner
from app.modules.workflows import service
from app.modules.workflows.browser import FILE, files_dir
from app.modules.workflows.models import Workflow, WorkflowRecord, WorkflowRun
from app.modules.workflows.service import WorkflowIn
from app.services import ratelimit
from app.services.events import get_bus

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
    until_node: str | None = Field(default=None, max_length=64)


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
        until_node=body.until_node,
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


# ---- rows saved by data.save steps ----

FORMULA_START = ("=", "+", "-", "@", "\t", "\r", "'")


def _cell(value: object) -> object:
    """A spreadsheet runs a cell starting with `=` as a formula: an apostrophe keeps it text."""
    if isinstance(value, dict | list):
        value = json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and value.startswith(FORMULA_START):
        return f"'{value}"
    return value


def _columns(rows: list[WorkflowRecord]) -> list[str]:
    seen: dict[str, None] = {}
    for r in rows:
        for k in r.data:
            seen.setdefault(k, None)
    return list(seen)


@router.get("/{workflow_id}/records", dependencies=READ)
def list_records(
    workflow_id: str,
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    s: Session = Depends(get_session),
) -> dict:
    _get(s, workflow_id)
    where = WorkflowRecord.workflow_id == workflow_id
    total = s.exec(select(func.count()).select_from(WorkflowRecord).where(where)).one()
    q = select(WorkflowRecord).where(where).order_by(col(WorkflowRecord.id).desc()).offset(offset).limit(limit)
    rows = list(s.exec(q).all())
    return {
        "total": total,
        "columns": _columns(rows),
        "rows": [r.model_dump(mode="json", exclude={"workflow_id"}) for r in rows],
    }


def _disposition(filename: str) -> dict[str, str]:
    """Content-Disposition safe for an HTTP header: ASCII fallback + RFC 5987 UTF-8 name.

    An HTTP header is latin-1, so a Vietnamese workflow name in `filename="..."` crashes the response.
    """
    ascii_name = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode() or "export"
    return {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"}


def _records(s: Session, workflow_id: str) -> list[WorkflowRecord]:
    q = select(WorkflowRecord).where(WorkflowRecord.workflow_id == workflow_id).order_by(col(WorkflowRecord.id))
    return list(s.exec(q.limit(100_000)).all())


def _base_name(wf: Workflow) -> str:
    return re.sub(r"[^\w-]+", "_", wf.name, flags=re.UNICODE).strip("_") or "workflow"


@router.get("/{workflow_id}/records.csv", dependencies=READ)
def export_records(workflow_id: str, s: Session = Depends(get_session)) -> Response:
    wf = _get(s, workflow_id)
    rows = _records(s, workflow_id)
    columns = _columns(rows)
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["#", "saved_at", "run_id", *columns])
    for r in rows:
        writer.writerow([r.id, r.created_at.isoformat(), r.run_id or "", *(_cell(r.data.get(c, "")) for c in columns)])
    return Response(
        out.getvalue().encode("utf-8-sig"),  # the BOM makes Excel read it as UTF-8
        media_type="text/csv; charset=utf-8",
        headers=_disposition(f"{_base_name(wf)}-data.csv"),
    )


@router.get("/{workflow_id}/records.txt", dependencies=READ)
def export_records_txt(
    workflow_id: str,
    cols: str = Query("", description="columns to join, comma-separated; default = all, in the order saved"),
    sep: str = Query("|", min_length=1, max_length=4),
    s: Session = Depends(get_session),
) -> Response:
    """One line per row, chosen columns joined by `sep` (default `email|password`-style)."""
    wf = _get(s, workflow_id)
    rows = _records(s, workflow_id)
    columns = [c.strip() for c in cols.split(",") if c.strip()] or _columns(rows)

    def cell(value: object) -> str:
        text = "" if value is None else str(value)
        return text.replace(sep, " ").replace("\n", " ").replace("\r", " ")  # keep one value per column

    lines = [sep.join(cell(r.data.get(c, "")) for c in columns) for r in rows]
    return Response(
        ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers=_disposition(f"{_base_name(wf)}-data.txt"),
    )


@router.delete("/{workflow_id}/records", dependencies=[Depends(require_permission("workflows.write"))])
def clear_records(workflow_id: str, s: Session = Depends(get_session)) -> dict[str, int]:
    _get(s, workflow_id)
    deleted = s.exec(delete(WorkflowRecord).where(col(WorkflowRecord.workflow_id) == workflow_id)).rowcount
    s.commit()
    get_bus().publish("workflows.records", {"workflow_id": workflow_id})
    return {"deleted": deleted}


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
