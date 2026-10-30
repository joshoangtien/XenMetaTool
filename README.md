# XenMetaTool

Ứng dụng desktop/web quản lý tài khoản các nền tảng AI và chạy tác vụ nền theo thời gian thực.

| Phần | Công nghệ | Thư mục |
|---|---|---|
| Shell desktop | Tauri v2 (Rust): khởi động/tắt backend, cấp token ngẫu nhiên mỗi lần mở app | `src-tauri/` |
| Giao diện | React 19 + Vite + Tailwind 4 + TanStack Query, chạy được cả trong trình duyệt | `frontend/` |
| Backend | FastAPI + SQLModel + Alembic, realtime qua SSE, cache, task runner | `backend/` |

Kiến trúc chi tiết và cách **thêm một module mới**: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## 1. Môi trường

Có 3 môi trường, chọn bằng `XENMETA_ENV`:

| | `local` | `test` | `production` |
|---|---|---|---|
| Dùng cho | máy dev, app desktop khi dev | `pytest` | server, bản desktop release |
| Database | SQLite (mặc định) hoặc Postgres | SQLite tạm | Postgres (server) / SQLite (desktop) |
| Realtime & cache | trong process, hoặc Redis | trong process | Redis (bắt buộc khi chạy nhiều instance) |
| API token | tuỳ chọn (để trống = tắt, có cảnh báo) | tắt | **bắt buộc**, ≥ 32 ký tự |
| Secret key (mã hoá mật khẩu) | tự sinh vào `data/secret.key` | tự sinh | **bắt buộc** (desktop: tự sinh trong thư mục app-data) |
| `/docs` (OpenAPI) | bật | bật | tắt |

Backend **không chịu khởi động** ở `production` nếu thiếu secret, CORS/hosts có `*`, hoặc log ở mức `DEBUG` (`backend/app/core/config.py`).

### Các file cấu hình

| File | Mục đích |
|---|---|
| `backend/.env.example` | Backend local, chạy không cần Docker. Copy thành `backend/.env` |
| `backend/.env.production.example` | Mẫu biến môi trường cho server production |
| `frontend/.env.example` | Vite: proxy dev, `VITE_API_URL`. Chỉ biến `VITE_*` được đưa vào bundle, và chúng là **công khai** |
| `.env.example` | Docker Compose (mật khẩu Postgres/Redis, token). Copy thành `.env` ở thư mục gốc |

Thứ tự ưu tiên khi đọc: biến môi trường của process → `.env.<env>` → `.env` → giá trị mặc định. Mọi file `.env*` đều bị gitignore, trừ các file `*.example`.

### Yêu cầu

Node 24 LTS + pnpm 12, Python 3.11+ (khuyên dùng 3.14) với [`uv`](https://docs.astral.sh/uv/), Rust (chỉ cần khi build app desktop), Docker (tuỳ chọn).

```bash
pnpm setup        # cài dependency của root, frontend và backend
```

---

## 2. Chạy local

### A. Không dùng Docker (SQLite, không cần cài gì thêm)

```bash
pnpm dev          # app desktop: Tauri tự chạy Vite và backend, kèm token ngẫu nhiên
```

Hoặc chỉ chạy bản web, mỗi lệnh ở một terminal:

```bash
pnpm backend      # http://127.0.0.1:18600 (tự reload khi sửa code)
```

```bash
pnpm web          # http://localhost:5173 (gọi /api qua proxy của Vite)
```

Tạo dữ liệu mẫu: `pnpm seed`, xem thêm tuỳ chọn trong `backend/scripts/seed_demo.py`.

### B. Chỉ dùng Docker cho hạ tầng (Postgres + Redis), app chạy native

```bash
cp .env.example .env                 # sửa POSTGRES_PASSWORD, REDIS_PASSWORD
docker compose up -d postgres redis
uv sync --project backend --extra server
```

Sau đó đặt các biến sau trong `backend/.env` rồi chạy `pnpm backend` và `pnpm web` như trên:

```
XENMETA_DATABASE_URL=postgresql+psycopg://xenmeta:<POSTGRES_PASSWORD>@127.0.0.1:5432/xenmeta
XENMETA_REDIS_URL=redis://:<REDIS_PASSWORD>@127.0.0.1:6379/0
```

### C. Toàn bộ stack trong Docker

```bash
cp .env.example .env
docker compose up --build                              # http://localhost:8080
docker compose up --build --scale backend=3            # nhiều instance, realtime đồng bộ qua Redis
```

`web` là nginx, vừa phục vụ SPA vừa load-balance `/api` tới các replica backend. Migration chạy một lần duy nhất bởi service `migrate`. Postgres và Redis chỉ bind vào `127.0.0.1`.

---

## 3. Production

**Server (web):** build image từ `backend/Dockerfile` và `frontend/Dockerfile` (hoặc dùng `docker-compose.yml`), đặt biến theo `backend/.env.production.example`:

```bash
uv run --project backend python -m app.core.security token    # XENMETA_API_TOKEN
uv run --project backend python -m app.core.security keygen   # XENMETA_SECRET_KEY: SAO LƯU KEY NÀY
```

- Chạy `alembic upgrade head` một lần cho mỗi lần deploy (`XENMETA_DB_AUTO_MIGRATE=false` trên các replica).
- Khi chạy nhiều replica: bắt buộc `XENMETA_REDIS_URL`, và đặt `XENMETA_TASK_RECOVER_ON_STARTUP=false`.
- Đặt HTTPS phía trước nginx, rồi bật dòng `Strict-Transport-Security` trong `frontend/nginx.conf`.
- Người dùng web nhập API token một lần cho mỗi phiên. Token chỉ lưu trong `sessionStorage` và mất khi đóng tab.

**Desktop:** `pnpm build`. Ở chế độ release, shell chạy file `xenmeta-backend(.exe)` đặt cạnh app với `XENMETA_ENV=production`. DB và secret key nằm trong thư mục app-data của hệ điều hành. Đóng gói backend bằng PyInstaller (entry `python -m app.main`) và khai báo nó là `externalBin` sidecar của Tauri.

---

## 4. Bảo mật: những gì đã có

| Rủi ro | Biện pháp |
|---|---|
| Lộ mật khẩu tài khoản trong DB | Mã hoá Fernet khi lưu (`EncryptedStr`). Danh sách tài khoản không bao giờ trả mật khẩu; xem mật khẩu phải gọi riêng và có ghi audit log |
| Process/trang web khác gọi API localhost | Bearer token (so sánh constant-time). Desktop: token ngẫu nhiên mỗi lần mở app |
| DNS rebinding tới `127.0.0.1` | Allow-list header `Host` (`XENMETA_ALLOWED_HOSTS`) |
| CSRF | Không dùng cookie (`credentials: 'omit'`), chỉ dùng bearer token |
| XSS | CSP chặt (Tauri và nginx); ESLint cấm `dangerouslySetInnerHTML`, `innerHTML`, `eval`; `openExternal` chỉ mở `http(s)` |
| Cấu hình production không an toàn | Kiểm tra lúc khởi động (`_production_guards`) |
| Rò rỉ dữ liệu qua cache/proxy | `Cache-Control: no-store` cho `/api`, cùng các header bảo mật (`nosniff`, `X-Frame-Options`, …) |
| Nhập liệu tuỳ ý | Pydantic validate (email, enum, độ dài), settings chỉ nhận key đã đăng ký, tham số job có giới hạn |
| Container | User không phải root, filesystem `read_only`, `cap_drop: ALL`, `no-new-privileges` |
| Dependency có lỗ hổng | CI chạy `pip-audit` và `pnpm audit` |

---

## 5. Kiểm thử và chất lượng code

```bash
pnpm check            # backend + frontend: lint, typecheck, test
pnpm check:backend    # ruff (gồm luật bảo mật bandit "S") + pytest
pnpm check:frontend   # tsc + eslint (gồm luật ranh giới module và bảo mật) + vitest
pnpm check:tauri      # cargo fmt + clippy
```

CI (`.github/workflows/ci.yml`) chạy tất cả các bước trên, kiểm tra migration khớp với model (`alembic check`), audit dependency và build Docker image.

> pnpm 12 mặc định từ chối các gói vừa publish dưới 24 giờ (`minimumReleaseAge`), để chống gói độc hại kịp bị gỡ trước khi bạn cài phải. Nếu `pnpm install` báo `ERR_PNPM_MINIMUM_RELEASE_AGE_VIOLATION`, hãy chờ hoặc chạy `pnpm clean --lockfile && pnpm install` để resolve sang bản cũ hơn. Đừng tắt policy này.
>
> Frontend dùng TypeScript 7 (`tsc`, bản native) để typecheck. Gói `typescript` trong `devDependencies` được alias sang TS 6 chỉ để typescript-eslint dùng (TS 7 chưa có JS API).

---

## 6. API

Mọi route `/api/*` cần `Authorization: Bearer <token>` khi token được cấu hình, trừ `/api/health`.

| Method | Path | |
|---|---|---|
| GET | `/api/health` | trạng thái và version (public) |
| GET | `/api/system/info` | version, env, các module đang bật |
| GET | `/api/events?topics=task.,accounts.` | **luồng realtime SSE** dùng chung cho toàn UI |
| GET/PUT | `/api/settings` | cài đặt runtime (chỉ nhận key đã đăng ký) |
| GET/POST | `/api/tasks` | danh sách / tạo task `{job, name, params}` |
| GET | `/api/tasks/jobs`, `/api/tasks/stats` | các job có thể chạy, thống kê theo trạng thái |
| POST | `/api/tasks/{id}/stop` | dừng task (kể cả khi task đang chạy ở instance khác) |
| GET | `/api/tasks/{id}/logs?after=` | lịch sử log; log mới đến qua event `task.log` |
| … | `/api/accounts/*` | CRUD tài khoản, `counts`, `password`, `sync`, `logout` |

Ở môi trường không phải production, xem đầy đủ tại `http://127.0.0.1:18600/docs`.
