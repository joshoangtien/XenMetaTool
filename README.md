# XenMetaTool

Desktop tool: **Tauri v2** (Rust shell) + **React/Vite/Tailwind** (web UI) + **FastAPI** (Python backend).

```
XenMetaTool/
├─ frontend/     React 19 + Vite + Tailwind 4 (UI, also runs standalone in a browser)
├─ backend/      FastAPI + SQLModel (SQLite), task runner with SSE logs — port 18600
└─ src-tauri/    Tauri shell; starts/stops the backend process with the app
```

## Requirements
Node + pnpm, Rust (cargo), Python 3.11+ and `uv`.

## Setup
```bash
pnpm install
pnpm --dir frontend install
uv sync --project backend
```

## Run
- Desktop app (starts Vite + backend automatically): `pnpm dev`
- Web only: `pnpm backend` in one terminal, `pnpm web` in another, open http://localhost:5173
- Backend tests: `uv run --project backend pytest backend`

## API
| Method | Path | |
|---|---|---|
| GET | `/api/health` | status + version |
| GET/POST | `/api/tasks` | list / create task |
| POST | `/api/tasks/{id}/stop` | stop running task |
| GET | `/api/tasks/{id}/logs` | SSE log stream |
| GET/PUT | `/api/settings` | key/value settings |

New job types go in `backend/app/` and are submitted through `runner.submit(name, job)`.

## Release build
`pnpm build` bundles the Tauri app. In release mode the shell looks for a
`xenmeta-backend(.exe)` next to the app binary — package the backend with PyInstaller
(`python -m app.main` entry) and ship it as a Tauri `externalBin` sidecar.
