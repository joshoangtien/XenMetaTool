# Kiến trúc

## Tổng quan

```
┌──────────── Tauri shell (Rust) ────────────┐
│ sinh token ngẫu nhiên → chạy backend        │
│ webview ──invoke('backend_config')──► token │
└───────────────┬─────────────────────────────┘
                │ HTTP + Bearer            ┌─────────── nginx (web) ───────────┐
 React SPA ─────┼──────────────────────────► SPA tĩnh + load-balance /api      │
  TanStack Query│  GET /api/events (SSE)   └──────┬──────────────┬────────────┘
  RealtimeClient│                                 ▼              ▼
                ▼                           backend #1  …   backend #N
         FastAPI backend ──── EventBus ◄──── Redis pub/sub ────►
          modules: system │ accounts │ tasks      Cache (memory | Redis)
                └──────── SQLite (local) | Postgres (server) ─────┘
```

**Luồng realtime:** module backend gọi `bus.publish("task.updated", data)`. `RedisBus` phát event tới mọi instance, và mỗi instance đẩy nó xuống các client SSE đang kết nối. Phía frontend, một kết nối duy nhất `RealtimeClient` nhận event, rồi hook `useRealtime` của module cập nhật cache TanStack Query (`setQueryData` / `invalidateQueries`). Không có polling. Chỉ khi stream bị mất thì query mới tự refetch mỗi 15–30 giây (`useFallbackInterval`). Sau khi kết nối lại, server gửi `system.hello` và client refetch toàn bộ để bù các event bị lỡ. Nếu version backend thay đổi, UI hiện thông báo "Có phiên bản mới".

## Backend: `backend/app/`

```
core/          config (theo môi trường), security (mã hoá), permissions, plans, errors, middleware, module contract
db/            engine (SQLite | Postgres), kiểu cột (UTCDateTime, EncryptedStr), migrate()
services/      events (Memory | Redis bus), cache (Memory | Redis)
modules/
  __init__.py  INSTALLED = ["system", "accounts", "tasks"]
  system/      health, info, settings, /events (SSE, lọc theo quyền/user)
  auth/        users, roles, sessions, đăng nhập/quên mật khẩu, principal.py (require_permission/feature)
  licenses/    key nâng cấp gói
  mail/        hộp thư tạm: providers/ (Guerrilla), poller nền, link chia sẻ cho guest
  accounts/    models · schemas · service (nghiệp vụ) · router (HTTP)
  tasks/       models · runner (concurrency, log, events) · jobs · router
  workflows/   models · nodes (loại node) · template ({{ }}) · engine (chạy graph trong task) · service · router
migrations/    Alembic (render_as_batch để chạy được trên SQLite)
```

### Thêm nền tảng tài khoản

Nền tảng là plugin trong `app/modules/accounts/platforms/`. Tab, form thêm tài khoản và nút thao tác ở frontend đều lấy từ `GET /api/accounts/platforms`, nên không cần sửa frontend.

1. Chỉ lưu tài khoản: thêm một `PlatformPlugin(...)` vào `catalog.py`, khai báo `credentials` là các loại secret nền tảng dùng.
2. Có thao tác: tạo subclass, khai báo `actions` (`CHECK`, `REFRESH_TOKEN`, `SYNC` hoặc `Action` riêng kèm nhãn theo ngôn ngữ) và viết `run_action`. Hàm trả về `ActionResult`; service tự lưu trạng thái, gói, hạn mức, ngày hết hạn và token mới.
3. Lỗi muốn hiện cho người dùng thì raise `PlatformError`, không để secret trong thông báo. Lỗi khác chỉ hiện "Action failed".

Secret nằm trong bảng `account_credential`, mã hoá từng dòng và không bao giờ trả về trong danh sách. Plugin chỉ dùng cách đăng nhập và API chính thức của nền tảng.

Import và export nằm ở `accounts/transfer.py` (JSON, CSV). Xuất kèm secret cần quyền `accounts.export_secrets` và được ghi log. Khi nhập, tài khoản trùng được nhận theo nền tảng + email; ô trống nghĩa là "không có giá trị", nên cập nhật không xoá dữ liệu đang có.

### Danh mục tài khoản

Admin (quyền `accounts.catalog`) sửa nền tảng, kiểu tài khoản và danh mục con ở trang **Danh mục**. DB là nguồn gốc; `PLATFORMS` và `ACCOUNT_TYPES` là bản đang chạy, được nạp lại mỗi khi có thay đổi (`accounts/catalog.py`). Hành vi vẫn nằm trong code: nền tảng có `key` trùng plugin thì giữ thao tác của plugin. Thêm nền tảng từ giao diện thì chỉ lưu được tài khoản, muốn kiểm tra tự động phải viết plugin. `key` không đổi được sau khi tạo; nền tảng hoặc kiểu còn tài khoản dùng thì không xóa được; xóa danh mục con thì tài khoản vẫn còn.

### Theo dõi tài khoản

- `validity` là trạng thái (`valid`, `expired`, `invalid`, `banned`, `unknown`), do plugin đặt hoặc người dùng đánh dấu tay. Kiểm tra thất bại (mạng, giới hạn) chỉ ghi `check_error`, không đổi trạng thái.
- Plugin ChatGPT chỉ dùng cách không cần đăng nhập và API nội bộ: đọc hạn và gói ngay trong access token, thử API key qua API công khai. Token còn hạn không có nghĩa tài khoản còn sống, nên trạng thái giữ nguyên; bị khóa phải đánh dấu tay.
- Secret 2FA nằm trong `account_credential`. Mã được tính ở backend (`GET /accounts/{id}/totp`), secret không rời server trừ khi xuất file.
- Nhập theo dòng (`format: "lines"`) không có quoting: dấu tách nằm trong giá trị sẽ lệch cột, dòng đó thường bị báo lỗi ở bước xem trước.
- Profile Chrome riêng chỉ có ở app desktop (`open_account_profile` trong `src-tauri`), là Chrome bình thường với thư mục dữ liệu riêng để giữ phiên đăng nhập. Nó không che giấu máy hay mạng.

### Hàng đợi tác vụ

`runner.submit` chỉ ghi một dòng `pending`; bộ điều phối nhận dòng đó khi `run_after` đã qua, còn slot `concurrency`, các `locks` đang rảnh và `task_group` chưa đầy (`group_concurrency`). Khai báo trong `JobSpec`:

- `resumable=True`: khi backend tắt hoặc chết, tác vụ quay lại hàng đợi thay vì lỗi. Job có thể chạy lại, nên lưu tiến độ bằng `ctx.state` + `ctx.save_state()` và bỏ qua phần đã xong. Nếu chết đúng lúc một phần việc vừa xong mà chưa kịp lưu, phần đó sẽ chạy lại một lần.
- `max_attempts` + `retry_delay`: tự thử lại khi lỗi tạm thời (`classify`: mạng, timeout, hoặc exception có `transient=True`), mỗi lần chờ gấp đôi. Lỗi khác dừng luôn.
- `locks`, `group`: hàm nhận params, trả về khóa như `account:<id>` và nhóm như `platform:kiro`.
- `public=False`: job không được chạy qua `POST /tasks`, phải qua endpoint riêng có kiểm tra quyền.

Thao tác chạy trực tiếp ngoài tác vụ dùng `runner.try_hold` / `runner.release` để giữ cùng khóa.

### Workflows

Workflow là graph kiểu n8n: một trigger (`trigger.manual`, `trigger.schedule`, `trigger.webhook`) nối tới các node hành động. Mỗi lần chạy là một task `workflows.run`, nên có sẵn hàng đợi, log, dừng và realtime; bảng `workflow_run` nối task với workflow, còn kết quả từng node nằm trong `task.state["nodes"]`.

- Engine đi từ trigger theo handle mà node chọn (`main`, `true`/`false`, `item`/`done`, `error`). Node được tới hai lần thì chạy hai lần. Graph có vòng bị từ chối khi lưu; muốn lặp thì dùng `flow.loop`. Tối đa 5000 bước mỗi lần chạy.
- Tham số dùng `{{ trigger.x }}`, `{{ nodes.<id>.body.items[0] }}`, `{{ item }}`, `{{ index }}`, `{{ now }}`. Chỉ tra đường dẫn, không chạy code (`template.py`). Ô chỉ có một placeholder giữ nguyên kiểu dữ liệu.
- `onError` của node: `stop` (mặc định), `continue`, hoặc `branch` (thêm handle `error`).
- Lịch: vòng nền mỗi 20 giây chạy workflow đã đến `next_run_at`; nhận việc bằng cách cập nhật có điều kiện nên nhiều instance không chạy trùng. Webhook: `POST /api/workflows/hooks/<key>`, không cần đăng nhập, chỉ khi workflow đang bật, giới hạn 60 lần/phút mỗi key. Key trong URL là bí mật duy nhất.
- Node `http.request` trên server không gọi được địa chỉ nội bộ (loopback, private, link-local), kể cả sau redirect, trừ khi đặt setting `workflows.http_private` = `1`. Ở local và app desktop mặc định là cho phép.
- Node có quyền riêng (`accounts.action` cần `accounts.write`, `mail.wait` cần `mail.use`): người lưu workflow phải có quyền đó. Khi chạy, thông báo và hộp thư là của người lưu cuối cùng.
- Lặp lại: mọi trigger có `repeat` (1 = một lần, 0 = đến khi bấm Dừng), `interval` (giây nghỉ giữa các lần) và `continue_on_error`. Hộp thoại Chạy ghi đè được cho một lần chạy. `{{ iteration }}` là số thứ tự lần chạy; bước Dừng (thành công) kết thúc mọi lần lặp. Node Lặp có thêm chế độ "theo số lần" (`{{ item }}` = 1…N).
- Log từng bước: engine ghi `▶ bước`, các dòng của bước, rồi `✓ bước (ms)` hoặc `✗ bước: lỗi`, và phát `workflows.log` kèm `node_id` để editor hiện trực tiếp (bảng nhật ký dưới canvas, lọc được theo bước). Mỗi node giữ 200 dòng gần nhất trong `state["nodes"][id]["logs"]`.
- Trình duyệt (`workflows/browser.py`, quyền `workflows.browser`): mở, đi tới trang, click, nhập chữ, chờ phần tử, lấy dữ liệu, chụp màn hình, đóng. Một trình duyệt cho cả lần chạy, giữ nguyên qua các vòng lặp và lần lặp (bước Mở với cùng cài đặt thì dùng lại), tự đóng khi lần chạy kết thúc. Chế độ hiển thị hoặc ẩn chọn ở bước Mở; backend không có màn hình (server) luôn chạy ẩn. Dùng **CloakBrowser** (Chromium stealth + API Playwright): cần license miễn phí (`workflows.cloakbrowser_key` hoặc `CLOAKBROWSER_LICENSE_KEY`, claim tại cloakbrowser.dev); lần đầu tự tải binary; có thể ghi đè binary bằng `workflows.browser_path` / `XENMETA_BROWSER_PATH`. Hồ sơ: mới mỗi lần, riêng cho workflow (`data/workflow-profiles/<id>`), hoặc của một tài khoản (`data/profiles/<id>`, cùng thư mục với "Mở bằng Chrome" ở app desktop). Ảnh chụp nằm ở `data/workflow-files/<run>` và xoá cùng workflow. Chữ nhập vào không bao giờ được ghi log. Ở server, trang web cũng không truy cập được mạng nội bộ (cùng quy tắc với HTTP Request).
- Bắt toast (`browser.toast`): thông báo toast (`.el-message`, `.el-notification`) tự biến mất nhanh, nên `action: watch` gắn một MutationObserver gom mọi toast hiện lên vào buffer trong trang; đặt watch TRƯỚC thao tác, rồi `action: read` (có thể chờ vài giây) đọc và xoá buffer. Trả về `toasts`, `last`, `count`.
- Kiểm tra kết quả (`browser.check`): chờ phần tử thành công hoặc thất bại, cái nào hiện trước thì đi nhánh `success` / `failure`; quá thời gian thì là lỗi (bật "Đi theo nhánh Lỗi" để xử lý như thất bại). Điền form (`browser.fill`): nhiều ô (input, select, checkbox) rồi bấm nút gửi trong một bước.
- Dữ liệu ngẫu nhiên (`data.random`): chữ, số trong khoảng, email, tên đăng nhập, họ tên, số điện thoại, mật khẩu, UUID, ngày sinh, chọn từ danh sách; dùng `secrets` nên mỗi lần một giá trị mới.
- Lưu dữ liệu (`data.save`): một dòng vào bảng `workflow_record` (tối đa 100 KB), xem ở tab Dữ liệu, xuất CSV (`GET /workflows/{id}/records.csv`, ô bắt đầu bằng `=`/`+`/`-`/`@` được thêm `'` để bảng tính không chạy như công thức), xoá cùng workflow.
- "Máy của người dùng" (cho phép mạng nội bộ khi `workflows.http_private` = `auto`) là môi trường không phải production, hoặc backend chỉ nghe trên loopback như app desktop.
- Thêm loại node: viết params model + `run` trong `workflows/nodes.py`, thêm vào `NODE_TYPES`, rồi khai báo phần giao diện (icon, field, nhãn) trong `frontend/src/modules/workflows/nodes.ts` và `i18n.ts`.

### Thêm module backend

1. Tạo `app/modules/<name>/` gồm `models.py`, `schemas.py`, `service.py` và `router.py`. Router dùng prefix `/<name>`.
2. Trong `__init__.py`, import `models` rồi khai báo:
   ```python
   module = Module(
       name="<name>",
       router=router,                 # tự mount dưới /api và tự áp auth
       jobs={"<name>.sync": JobSpec(run=sync_job, params=SyncParams)},
       settings={"<name>.interval": "60"},
       on_startup=..., on_shutdown=...,
   )
   ```
3. Thêm `"<name>"` vào `INSTALLED` trong `app/modules/__init__.py`.
4. Tạo migration: `uv run alembic revision --autogenerate -m "<name>: ..."`, đọc lại file sinh ra, rồi chạy `alembic upgrade head`.
5. Khai báo permission (`permissions={"<name>.read": "..."}`), gắn `dependencies=[Depends(require_permission("<name>.read"))]` cho route, và khai báo `event_permissions={"<name>.": "<name>.read"}` để chỉ người có quyền mới nhận event.
6. Phát realtime khi dữ liệu thay đổi: `get_bus().publish("<name>.changed", {...})`, thêm `user=<id>` nếu chỉ một người cần nhận. Thông báo cho người dùng: `notify(title, message, level, user=...)`.

Quy ước: nghiệp vụ đặt trong `service.py` (không phụ thuộc HTTP, job tái sử dụng được); router chỉ map HTTP sang service. Không bao giờ log hoặc cache secret.

Có thể tắt module lúc chạy bằng `XENMETA_DISABLED_MODULES=accounts`. Màn hình tương ứng ở frontend cũng tự ẩn.

## Frontend: `frontend/src/`

```
core/       hạ tầng, không có UI nghiệp vụ
  env.ts            nơi duy nhất đọc import.meta.env
  platform.ts       Tauri vs browser: openExternal (chỉ http/https), copyText, backend_config
  api/              client fetch (bearer, tự refresh và retry khi gặp 401, ApiError + code)
  auth/             session (access token trong bộ nhớ, refresh single-flight), useMe/useCan/<Can>
  realtime/         SSE parser, RealtimeClient (reconnect + backoff), hooks
  query/            QueryClient mặc định
  i18n/             init i18next + chuỗi dùng chung (app, header, common, …)
  module.ts         contract AppModule + defineModule
  notifications.ts  store chuông thông báo
  theme.tsx
shared/     khối UI dùng lại được, không biết gì về nghiệp vụ
  components/ui/    primitive của shadcn
  components/       PageHeader, EmptyState, ErrorBoundary, PageSkeleton, ProgressBar, …
  hooks/, lib/      useNow, useMediaQuery, format, utils
modules/    mỗi tính năng là một thư mục
  index.ts          registry: danh sách module duy nhất của app
  <id>/
    index.ts        defineModule({...}) + public API cho module khác dùng
    page.tsx        màn hình (lazy load, tách chunk riêng)
    api.ts          gọi API + query keys
    hooks.ts        useQuery / useMutation / useRealtime
    types.ts, lib.ts, components/, i18n.ts (vi/en/zh, typed)
app/        shell: providers, routes, layout (sidebar, header, command menu), realtime bridge
```

### Ranh giới giữa các tầng (ESLint chặn khi vi phạm)

- `core/` không import `shared/` (trừ `shared/lib`), `modules/` hay `app/`.
- `shared/` không import `modules/` hay `app/`.
- Module khác chỉ được import qua public API `@/modules/<id>`, không bao giờ `@/modules/<id>/hooks`. Bên trong một module thì dùng đường dẫn tương đối (`./api`).
- Không dùng `dangerouslySetInnerHTML`, `innerHTML`, `eval`, `javascript:`; không ghi secret vào `localStorage`.

### Trình editor Workflows

Canvas dùng React Flow (`modules/workflows/components/editor.tsx`). Tương tác chính:
- **Thêm node:** kéo thả từ palette vào canvas (HTML5 drag, có fallback `text/plain` cho webview Tauri), hoặc bấm vào item palette để nối tiếp sau node đang chọn.
- **Chuột phải node:** menu Nhân bản / Ngắt mọi kết nối / Xoá (`onNodeContextMenu`). Chuột phải mũi tên: Xoá mũi tên (`onEdgeContextMenu`).
- **Nối lại mũi tên:** kéo đầu một cạnh sang node/handle khác (`onReconnect` + `reconnectEdge`); thả ra chỗ trống thì xoá cạnh (`onReconnectStart`/`onReconnectEnd`). Quy tắc chống vòng lặp (`isValidConnection`) vẫn áp dụng.

### Thêm module frontend

1. Tạo `src/modules/<id>/` gồm `page.tsx`, `i18n.ts` (đủ 3 ngôn ngữ, cùng cấu trúc, có key `title`) và `index.ts`:
   ```ts
   export default defineModule({
     id: '<id>',
     path: '/<id>',
     page: lazy(() => import('./page')),
     nav: { group: 'workspace', icon: Boxes, order: 40 },
     i18n,
     backend: '<id>',                 // ẩn màn hình nếu backend tắt module này
     permission: '<id>.read',         // ẩn menu/route nếu user không có quyền
     useRealtime: useXxxRealtime,     // luôn được mount, giữ cache đồng bộ
     useCommands: () => [...],        // thêm lệnh vào command palette (Ctrl K)
   })
   export type { XxxMessages } from './i18n'
   ```
2. Import module vào `src/modules/index.ts`, và thêm kiểu message vào `ModuleMessages` trong `src/app/i18n.ts` để `t('<id>.…')` được kiểm tra kiểu.
3. Route, sidebar, breadcrumb, command palette, realtime và i18n được nối tự động. `registry.test.ts` kiểm tra id/path không trùng và các ngôn ngữ có đủ key.

### Giao diện đồng nhất

- Mỗi trang dùng `PageHeader` và các thẻ `Card` với `rounded-2xl shadow-soft`. Trạng thái rỗng dùng `EmptyState`, trạng thái đang tải dùng `Skeleton`/`PageSkeleton`. Màu chỉ lấy từ token trong `index.css` (`success`, `warning`, `info`, `destructive`, …).
- Mỗi trang được bọc `ErrorBoundary` riêng: một module bị crash thì phần còn lại của app vẫn chạy.
- Màn hình hẹp (< 768px): sidebar tự thu thành thanh icon.
- Tôn trọng tuỳ chọn "reduce motion" của hệ điều hành (`MotionConfig reducedMotion="user"`).
