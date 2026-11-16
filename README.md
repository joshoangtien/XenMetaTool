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
| Đăng nhập | email + mật khẩu; tài khoản đầu tiên là admin | như local | email + mật khẩu; admin qua `XENMETA_BOOTSTRAP_ADMIN_EMAIL` hoặc CLI |
| Email (quên mật khẩu) | in ra log backend (`console`) | lưu trong bộ nhớ | **bắt buộc** `smtp` hoặc `disabled` |
| Service token (`XENMETA_API_TOKEN`) | tuỳ chọn | tắt | tuỳ chọn; nếu đặt thì ≥ 32 ký tự |
| Secret key (mã hoá mật khẩu) | tự sinh vào `data/secret.key` | tự sinh | **bắt buộc** (desktop: tự sinh trong thư mục app-data) |
| `/docs` (OpenAPI) | bật | bật | tắt |

Backend **không chịu khởi động** ở `production` nếu thiếu secret key, mail đang là `console`, CORS/hosts có `*`, hoặc log ở mức `DEBUG` (`backend/app/core/config.py`).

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
pnpm dev          # app desktop (dev): mở server https://shop.xenmeta.com; XENMETA_DEV_LOCAL=1 để dùng Vite + `pnpm backend` trên máy
```

Hoặc chỉ chạy bản web, mỗi lệnh ở một terminal:

```bash
pnpm backend      # http://127.0.0.1:18600 (tự reload khi sửa code)
```

```bash
pnpm web          # http://localhost:5173 (gọi /api qua proxy của Vite)
```

Tạo dữ liệu mẫu: `pnpm seed`, xem thêm tuỳ chọn trong `backend/scripts/seed_demo.py`.

Lần đầu mở app: đăng ký một tài khoản, tài khoản đầu tiên tự động là **admin**. Ở local, email (liên kết đặt lại mật khẩu, xác minh) được in ra log của backend thay vì gửi thật.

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
uv run --project backend python -m app.core.security keygen   # XENMETA_SECRET_KEY: SAO LƯU KEY NÀY
```

- Chạy `alembic upgrade head` một lần cho mỗi lần deploy (`XENMETA_DB_AUTO_MIGRATE=false` trên các replica).
- Khi chạy nhiều replica: bắt buộc `XENMETA_REDIS_URL`, và đặt `XENMETA_TASK_RECOVER_ON_STARTUP=false`.
- Đặt HTTPS phía trước nginx, rồi bật dòng `Strict-Transport-Security` trong `frontend/nginx.conf`.
- Tạo admin đầu tiên bằng `XENMETA_BOOTSTRAP_ADMIN_EMAIL` (người đăng ký bằng email đó sẽ là admin) hoặc bằng CLI (xem mục 4).
- Cấu hình SMTP để có quên mật khẩu và xác minh email. Nên bật `XENMETA_REQUIRE_EMAIL_VERIFICATION=true`.

**Desktop:** `pnpm build`. App desktop là cửa sổ đăng nhập vào server XenMetaTool (mặc định `https://shop.xenmeta.com`): giống hệt bản web — cùng giao diện, tài khoản, phân quyền và dữ liệu; server cập nhật thì app tự có bản mới. App không còn chạy backend/SQLite trên máy. Đổi server: biến môi trường `XENMETA_SERVER_URL=https://…` hoặc file `server.json` (`{"url": "https://…"}`) trong thư mục cấu hình của app (Windows: `%APPDATA%\com.xenmeta.tool\`). Chỉ nhận `https://` (hoặc `http://localhost` khi phát triển). Lệnh riêng của desktop (mở Chrome theo profile tài khoản, copy) chỉ cho đúng domain server đó gọi.

---

## 4. Người dùng, phân quyền và key nâng cấp

**Đăng nhập.** Email + mật khẩu (argon2id, tối thiểu 10 ký tự). Access token sống 15 phút và chỉ giữ trong bộ nhớ. Refresh token xoay vòng mỗi lần dùng; trên web nó nằm trong cookie `httpOnly; SameSite=Strict; Path=/api/auth`. Nếu một refresh token cũ bị dùng lại, hệ thống coi là bị đánh cắp và thu hồi cả phiên. Đổi hoặc reset mật khẩu, hay bị vô hiệu hoá, đều đăng xuất các phiên khác ngay lập tức (qua realtime). Có giới hạn số lần thử cho đăng nhập (khoá 15 phút sau 5 lần sai), đăng ký, quên mật khẩu và kích hoạt key. Thông báo lỗi chung, không tiết lộ email nào đã đăng ký.

**Phân quyền (RBAC).**
- **Permission** do từng module khai báo trong code (`Module.permissions`, dạng `<module>.<action>`).
- **Role** lưu trong DB và sửa được từ màn hình Người dùng & phân quyền. Role hệ thống: `admin` (`*`, không sửa được), `user`, `viewer`.
- Backend kiểm tra bằng `Depends(require_permission("accounts.delete"))`. Frontend dùng `useCan()` / `<Can>` và trường `permission` của module để ẩn menu và nút.
- **Chống leo thang quyền:** không ai cấp được quyền mà chính mình không có, và luôn còn ít nhất một admin đang hoạt động.
- Event realtime được lọc theo quyền (`Module.event_permissions`) và theo user nhận.

**Gói và key nâng cấp.**
- Gói định nghĩa trong `backend/app/core/plans.py`: `free`, `pro`, `business`, mỗi gói có features và limits.
- Admin tạo key ở màn hình Key nâng cấp (dạng `XENM-XXXXX-XXXXX-XXXXX-XXXXX`, 100 bit ngẫu nhiên). Key chỉ hiển thị một lần; DB chỉ lưu SHA-256.
- Mỗi key có số lượt dùng, thời hạn gói (hoặc vĩnh viễn), hạn kích hoạt, và có thể thu hồi.
- Người dùng kích hoạt key ở "Tài khoản của tôi". Cùng gói thì cộng dồn thời hạn, không cho hạ cấp. Hết hạn thì tự về `free`.
- Code kiểm tra gói bằng `require_feature("accounts.bulk")` hoặc `principal.limit("bulk_actions")`. Hiện giới hạn xoá hàng loạt (free: 50) dùng cơ chế này.

**CLI quản trị** (không cần UI hay email):

```bash
uv run --project backend python -m app.cli create-admin --email you@example.com
```

```bash
uv run --project backend python -m app.cli reset-password --email you@example.com
```

```bash
uv run --project backend python -m app.cli set-roles --email bob@example.com --roles admin
```

```bash
uv run --project backend python -m app.cli generate-keys --plan pro --days 30 --count 5
```

---

## 5. Hộp thư tạm (temp mail)

Màn hình **Hộp thư tạm** (quyền `mail.use`, mặc định có ở role `user`) dùng API công khai của Guerrilla Mail:

- **Tạo địa chỉ:** lần đầu mở trang, app tự sinh một địa chỉ. Người dùng có thể tạo thêm, tự đặt tên trước @, chọn tên miền (mọi tên miền của Guerrilla đều về cùng một hộp thư), và thêm ghi chú. Danh sách địa chỉ đã tạo được lưu lại. Gói free lưu tối đa 10 địa chỉ, pro 200.
- **Nhận thư realtime:** backend lưu phiên Guerrilla (`sid_token`, mã hoá trong DB). Poller nền kiểm tra các hộp thư đang có người xem rồi đẩy event `mail.message` cho chủ hộp thư. Bấm Refresh hoặc bật "Tự làm mới" để kiểm tra ngay.
- **Thư được cache vào DB,** kể cả nội dung, nên vẫn đọc được sau khi Guerrilla xoá (khoảng 1 giờ). Thư xác minh được nhận diện tự động và tách mã OTP để sao chép nhanh.
- **Chia sẻ cho guest:** nút QR tạo link `…/#/shared?k=<key>`. Key ngẫu nhiên 256 bit, DB chỉ lưu hash, và có thể đổi hoặc tắt link bất cứ lúc nào. Người có link chỉ đọc được: không thấy ghi chú, không đổi được trạng thái đã đọc hay gắn sao. Key gửi qua header `X-Share-Key`, không nằm trong URL của request nên không lọt vào log của server.
- **Hiển thị an toàn:** HTML của email hiển thị trong `<iframe sandbox="">` (không chạy script, không cùng origin, không submit form), kèm CSP chặn mọi tài nguyên bên ngoài, nên pixel theo dõi không tải được.
- **Bảo vệ provider:** Refresh có rate limit theo người dùng và theo IP của guest; poller nền bỏ qua hộp thư vừa được kiểm tra trong 5 giây trước đó.

Muốn thêm nhà cung cấp khác: viết một class theo `MailProvider` trong `backend/app/modules/mail/providers/` rồi đăng ký trong `get_provider`.

## 6. Bảo mật: những gì đã có

| Rủi ro | Biện pháp |
|---|---|
| Lộ mật khẩu tài khoản trong DB | Mã hoá Fernet khi lưu (`EncryptedStr`). Danh sách tài khoản không bao giờ trả mật khẩu; xem mật khẩu phải gọi riêng và có ghi audit log |
| Truy cập trái phép | Mọi route (trừ health và các route đăng nhập) cần session; quyền kiểm tra từng endpoint; token chỉ lưu dạng hash |
| Đánh cắp phiên | Access token ngắn hạn chỉ trong bộ nhớ, refresh token httpOnly xoay vòng và phát hiện bị dùng lại, thu hồi tức thì |
| Dò mật khẩu / dò email | argon2id, rate limit + khoá tài khoản tạm thời, thông báo lỗi chung, thời gian phản hồi như nhau |
| DNS rebinding tới `127.0.0.1` | Allow-list header `Host` (`XENMETA_ALLOWED_HOSTS`) |
| CSRF | API dùng bearer token. Cookie refresh có `SameSite=Strict`, chỉ gửi tới `/api/auth`, và còn bắt buộc header `X-XM-Client` |
| XSS | CSP chặt (Tauri và nginx); ESLint cấm `dangerouslySetInnerHTML`, `innerHTML`, `eval`; `openExternal` chỉ mở `http(s)` |
| Cấu hình production không an toàn | Kiểm tra lúc khởi động (`_production_guards`) |
| Rò rỉ dữ liệu qua cache/proxy | `Cache-Control: no-store` cho `/api`, cùng các header bảo mật (`nosniff`, `X-Frame-Options`, …) |
| Nhập liệu tuỳ ý | Pydantic validate (email, enum, độ dài), settings chỉ nhận key đã đăng ký, tham số job có giới hạn |
| Container | User không phải root, filesystem `read_only`, `cap_drop: ALL`, `no-new-privileges` |
| Dependency có lỗ hổng | CI chạy `pip-audit` và `pnpm audit` |

---

## 7. Kiểm thử và chất lượng code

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

## 8. Gộp với bot Telegram

Bot bán hàng Telegram (repo `telegram-bot`) đã chuyển vào đây thành module **`shop`**
(`backend/app/modules/shop/`), dùng chung một database và một chuỗi migration. Bảng của bot có tiền tố `shop_`
(`shop_customers`, `shop_orders`, …) để không lẫn với bảng `user` của XenMetaTool.

Trạng thái:
- **Giai đoạn 1** xong: models, migration `0011`, công cụ chuyển dữ liệu.
- **Giai đoạn 2** xong: toàn bộ code bot (aiogram, services) nằm trong `app/modules/shop/`, test ở
  `backend/tests/shop/` (chạy chung `uv run pytest`). Bot chạy thành container `bot`.
- **Giai đoạn 3** xong: API quản trị shop chạy trong backend FastAPI (bên dưới).
- **Giai đoạn 4** xong: giao diện quản trị shop là các màn React trong XenMetaTool (nhóm menu **Shop bán hàng**);
  web admin aiohttp cũ của bot đã bỏ.
- **Giai đoạn 5** xong: bán key nâng cấp XenMetaTool qua bot và liên kết Telegram ↔ tài khoản XenMeta (bên dưới).

### Bán key XenMetaTool qua bot

Tạo sản phẩm kiểu giao **Key XenMetaTool** (Kho hàng → Thêm sản phẩm), chọn gói (`pro`, `business`) và số ngày
(để trống = trọn đời). Khi khách thanh toán (ví hoặc chuyển khoản), mỗi đơn sinh key mới dùng 1 lần vào bảng
`license_key` (ghi chú `shop-order:<id>`) trong cùng transaction, rồi giao như hàng trong kho: tải lại trong mục Đơn
hàng, đổi hàng bảo hành thì sinh key mới. Hủy đơn thì key chưa dùng bị thu hồi (gói đã kích hoạt vẫn giữ).

Khách kích hoạt bằng cách dán key ở **Hồ sơ → Gói dịch vụ** của XenMetaTool, hoặc bấm **⚡ Kích hoạt** ngay trong bot
nếu đã liên kết tài khoản (cùng quy tắc: cùng gói thì cộng dồn ngày, không cho hạ gói). Trang web có thể thấy gói mới
chậm tối đa 30 giây (bộ nhớ đệm phiên đăng nhập).

### Liên kết Telegram

Ở **Hồ sơ → Liên kết Telegram**, bấm **Liên kết Telegram**: app tạo mã dùng 1 lần (15 phút, chỉ lưu SHA-256) và mở
`t.me/<bot>?start=link_<mã>`; bot xác nhận là xong (không mở được link thì gửi lệnh `/start link_<mã>` hiện trên trang).
Mỗi tài khoản XenMeta gắn với 1 Telegram. Gỡ liên kết ở trang Hồ sơ hoặc nút **Gỡ liên kết** trong mục 👤 Tài khoản
của bot. API `/api/shop/account-link` chỉ cần đăng nhập, không cần quyền `shop.*`.

### Giao diện quản trị

| Màn | Đường dẫn | Quyền |
|---|---|---|
| Tổng quan shop | `#/shop` | `shop.view` |
| Kho hàng (danh mục, sản phẩm, nhập kho dòng/zip, file giao kèm, menu bot) | `#/shop/catalog` | `shop.catalog` |
| Đơn hàng | `#/shop/orders` | `shop.orders` |
| Bảo hành | `#/shop/warranty` | `shop.orders` |
| Khách hàng | `#/shop/customers` | `shop.customers` |
| Tiền (nạp, đối soát, sổ cái, Binance Pay) | `#/shop/money` | `shop.money` |
| Marketing (sự kiện, mini game, điểm danh/giới thiệu, mã giảm giá, thông báo) | `#/shop/marketing` | `shop.marketing` |
| Báo cáo (+ tải CSV) | `#/shop/reports` | `shop.view` |
| Blog (soạn thảo Tiptap, chia sẻ, mật khẩu, xem trước) | `#/shop/blog` | `shop.blog` |

Mỗi màn là một module frontend `src/modules/shop*/`; module `shop` giữ client API, chuỗi giao diện và thành phần dùng
chung. Lệnh `/web` trong bot gửi link `WEB_BASE_URL/#/shop` — đăng nhập bằng tài khoản XenMetaTool.

### API shop trong backend

| Đường dẫn | Ai gọi | Ghi chú |
|---|---|---|
| `/api/shop/*` | web admin (đăng nhập XenMeta) | 71 thao tác: kho, đơn, bảo hành, khách, tiền, Binance, sự kiện, game, mã giảm giá, thông báo, báo cáo, blog |
| `/api/shop/webhook/payment/sepay` | SePay | thay cho `/webhook/payment/sepay` của bot cũ — đổi URL trong SePay ở bước chuyển chính thức |
| `/blog`, `/blog/{slug}`, `/media/{ảnh}` | người đọc | trang HTML do backend dựng; nginx chuyển tiếp về backend |

Quyền (gán cho vai trò trong Cài đặt → Vai trò; vai trò `admin` có tất cả):
`shop.view` (tổng quan, báo cáo), `shop.catalog` (danh mục, sản phẩm, kho), `shop.orders` (đơn, bảo hành),
`shop.customers` (khách, số dư), `shop.money` (nạp tiền, đối soát, Binance), `shop.marketing` (sự kiện, game,
điểm danh/giới thiệu, mã giảm giá, thông báo), `shop.blog`.

Backend đọc `bot.env` (không bắt buộc) để có token gửi tin Telegram và khóa kho; thiếu thì API shop trả `503`,
phần còn lại của XenMetaTool vẫn chạy. Backend chỉ **gửi** tin Telegram (giao hàng, báo khách), không polling —
chạy nhiều bản backend vẫn an toàn. Lỗi nghiệp vụ trả `400 {"detail": "...", "code": "shop.invalid"}`.

Bot cũ (repo `telegram-bot`) vẫn chạy độc lập cho tới bước chuyển chính thức.

### Chạy bot

```bash
cp bot.env.example bot.env          # BOT_TOKEN, ADMIN_IDS, STOCK_ENCRYPTION_KEY, ngân hàng, SePay, Binance…
docker compose --profile shop up -d --build
```

- Bot nằm trong profile `shop`: `docker compose up` thường **không** bật bot.
- Chỉ chạy **1 bản** bot. **Không** dùng token của bot đang chạy thật để thử: 2 nơi cùng token sẽ giành tin nhắn của
  khách. Tạo bot thử bằng @BotFather.
- Bot dùng chung Postgres/Redis của stack (`DATABASE_URL`, `REDIS_URL` trong `bot.env` bị compose ghi đè).
  Chạy ngoài Docker: để trống `DATABASE_URL` thì bot dùng `XENMETA_DATABASE_URL`; URL `postgresql+asyncpg://` cũ
  tự đổi sang driver `psycopg`.
- Container bot chỉ polling + vòng lặp nền (hết hạn đơn chờ CK, đọc Binance Pay), có `/health` nội bộ cho
  healthcheck; không mở cổng ra ngoài. Webhook SePay, `/blog` và trang quản trị do backend phục vụ.
- aiogram 3.31 yêu cầu `pydantic < 2.14` nên backend dùng pydantic 2.13.

### Chuyển chính thức trên NUC (bot cũ → XenMetaTool)

Script `deploy/nuc-cutover.sh` làm trọn các bước, chỉ đọc database bot cũ và hỏi `yes` trước bước ghi:

```bash
cd ~/xenmetatool                      # repo này trên NUC
OLD_DIR=~/telegram-bot ./deploy/nuc-cutover.sh prepare    # tạo .env (production, https://shop.xenmeta.com) + bot.env từ .env bot cũ
OLD_DIR=~/telegram-bot ./deploy/nuc-cutover.sh rehearse   # backup + chạy thử chuyển dữ liệu; bot cũ vẫn chạy
OLD_DIR=~/telegram-bot ./deploy/nuc-cutover.sh cutover    # tắt bot cũ, backup cuối, chuyển thật, chép file upload, bật stack mới
```

Sau đó đổi Cloudflare Tunnel của `shop.xenmeta.com` từ `localhost:3400` sang `localhost:8080`. SePay không cần đổi:
đường cũ `/webhook/payment/sepay` được chuyển tiếp. Có lỗi thì chạy `./deploy/nuc-cutover.sh rollback` (bật lại bot cũ).
Backup nằm ở `~/xenmeta-backups/<thời gian>-cutover/` (dump database, file upload, .env cũ).
Muốn chuyển cả dữ liệu app desktop: thêm `XENMETA_SQLITE=/đường/dẫn/xenmeta.db XENMETA_SECRET_KEY_FILE=/đường/dẫn/secret.key`
từ bước `prepare`.

### Chuyển dữ liệu cũ vào database chung

Chạy **trước** lần khởi động server đầu tiên, trên database Postgres mới tạo (`XENMETA_DATABASE_URL`):

```bash
cd backend
# 1) dữ liệu app desktop (file SQLite) — chép bản sao, file gốc không bị sửa
uv run python -m app.cli import-xenmeta --sqlite /path/to/xenmeta.db --dry-run
uv run python -m app.cli import-xenmeta --sqlite /path/to/xenmeta.db
# 2) dữ liệu bot Telegram — database bot được mở CHỈ ĐỌC
uv run python -m app.cli import-shop --source postgresql://bot:pass@host:5432/bot --dry-run
uv run python -m app.cli import-shop --source postgresql://bot:pass@host:5432/bot
```

- `--dry-run` chạy hết rồi rollback; bảng kết quả so số dòng từng bảng và tổng tiền (số dư, đơn, sổ cái, nạp).
  Lệch bất kỳ chỗ nào thì tự rollback, không ghi gì.
- Đích đã có dữ liệu thì từ chối (không bao giờ ghi đè). Danh mục mặc định do migration tạo được thay bằng bản của nguồn.
- Bot phải ở migration mới nhất (`0011`) trước khi chuyển.
- Dữ liệu mã hóa được chép nguyên: server phải dùng **đúng `secret.key` của app desktop** (`XENMETA_SECRET_KEY` hoặc
  `XENMETA_SECRET_KEY_FILE`) và **đúng `STOCK_ENCRYPTION_KEY` của bot**.
- Nên chạy thử trên bản sao trước: `pg_dump` database bot rồi `pg_restore` vào một database tạm, chuyển từ bản tạm.

## 9. API

Mọi route `/api/*` cần `Authorization: Bearer <access token>` (hoặc service token), trừ `/api/health` và các route đăng nhập công khai.

| Method | Path | |
|---|---|---|
| GET | `/api/health` | trạng thái và version (public) |
| POST | `/api/auth/register`, `/login`, `/refresh`, `/logout` | đăng ký, đăng nhập, xoay vòng token, đăng xuất (public) |
| POST | `/api/auth/password/forgot`, `/password/reset`, `/email/verify` | quên mật khẩu, đặt lại, xác minh email (public) |
| GET/PATCH | `/api/auth/me` | hồ sơ, roles, permissions, gói |
| GET/DELETE | `/api/auth/sessions` | phiên đăng nhập của tôi, thu hồi |
| … | `/api/users`, `/api/roles`, `/api/permissions` | quản trị người dùng và vai trò |
| POST | `/api/licenses/redeem` | kích hoạt key nâng cấp |
| GET/POST | `/api/licenses`, `/api/licenses/{id}/revoke` | tạo, xem, thu hồi key (admin) |
| GET/POST | `/api/mail/boxes` | hộp thư tạm của tôi / tạo mới `{domain, local_part?}` |
| PATCH/DELETE | `/api/mail/boxes/{id}` | ghi chú, đổi tên miền / xoá |
| POST | `/api/mail/boxes/{id}/refresh`, `/share` | kiểm tra thư mới, tạo/đổi link chia sẻ |
| GET | `/api/mail/boxes/{id}/messages[/{mid}]` | danh sách thư / nội dung (đánh dấu đã đọc) |
| GET/POST | `/api/mail/shared[/messages[/{mid}]]`, `/api/mail/shared/refresh` | **guest**, chỉ đọc, header `X-Share-Key` |
| GET | `/api/system/info` | version, env, các module đang bật |
| GET | `/api/events?topics=task.,accounts.` | **luồng realtime SSE** dùng chung cho toàn UI |
| GET/PUT | `/api/settings` | cài đặt runtime (chỉ nhận key đã đăng ký) |
| GET/POST | `/api/tasks` | danh sách / tạo task `{job, name, params}` |
| GET | `/api/tasks/jobs`, `/api/tasks/stats` | các job có thể chạy, thống kê theo trạng thái |
| POST | `/api/tasks/{id}/stop` | dừng task (kể cả khi task đang chạy ở instance khác) |
| GET | `/api/tasks/{id}/logs?after=` | lịch sử log; log mới đến qua event `task.log` |
| … | `/api/accounts/*` | CRUD tài khoản, `counts`, `password`, `sync`, `logout` |

Ở môi trường không phải production, xem đầy đủ tại `http://127.0.0.1:18600/docs`.
