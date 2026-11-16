#!/usr/bin/env bash
# Chuyển bot Telegram (repo telegram-bot) sang XenMetaTool trên NUC.
#
#   ./deploy/nuc-cutover.sh prepare    # tạo .env + bot.env cho stack mới (không đụng bot cũ)
#   ./deploy/nuc-cutover.sh check      # kiểm tra điều kiện (không ghi gì)
#   ./deploy/nuc-cutover.sh rehearse   # backup + chạy thử chuyển dữ liệu; bot cũ VẪN CHẠY
#   ./deploy/nuc-cutover.sh cutover    # tắt bot cũ, chuyển dữ liệu thật, bật stack mới (hỏi xác nhận)
#   ./deploy/nuc-cutover.sh verify     # kiểm tra stack mới sau khi bật
#   ./deploy/nuc-cutover.sh rollback   # tắt bot mới, bật lại bot cũ
#
# Biến môi trường (có mặc định):
#   OLD_DIR=~/telegram-bot           thư mục repo bot cũ (có docker-compose.yml + .env)
#   DOMAIN=shop.xenmeta.com          hostname Cloudflare Tunnel đang trỏ vào bot cũ (giữ nguyên để link blog cũ vẫn mở được)
#   BACKUP_DIR=~/xenmeta-backups     nơi lưu bản backup (dump database + file upload + .env cũ)
#   XENMETA_SQLITE=                  (tùy chọn) đường dẫn xenmeta.db của app desktop để chuyển luôn dữ liệu desktop
#   XENMETA_SECRET_KEY_FILE=         (tùy chọn) secret.key của app desktop — BẮT BUỘC nếu có XENMETA_SQLITE
#   NO_BUILD=1                       không build lại image (đã build sẵn)
#
# Nguyên tắc an toàn: database bot cũ chỉ được ĐỌC (pg_dump); dữ liệu cũ không bị xóa; mọi bước ghi đều hỏi lại.
set -euo pipefail

NEW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OLD_DIR="${OLD_DIR:-$HOME/telegram-bot}"
DOMAIN="${DOMAIN:-shop.xenmeta.com}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/xenmeta-backups}"
XENMETA_SQLITE="${XENMETA_SQLITE:-}"
XENMETA_SECRET_KEY_FILE="${XENMETA_SECRET_KEY_FILE:-}"
STAMP="$(date +%Y%m%d-%H%M%S)"
BUILD=(--build)
[[ "${NO_BUILD:-}" == 1 ]] && BUILD=() # NO_BUILD=1: dùng image đã build sẵn
SRC_DB=botsrc # database tạm trong postgres mới, chứa bản dump của bot cũ (nguồn chỉ đọc cho import-shop)

red() { printf '\033[31m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
step() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
die() { red "LỖI: $*"; exit 1; }
confirm() {
  local answer
  read -r -p "$1 Gõ 'yes' để tiếp tục: " answer || true
  [[ "$answer" == "yes" ]] || die "đã dừng (không xác nhận 'yes')"
}
env_get() { # env_get FILE KEY -> giá trị (bỏ dấu nháy)
  [[ -f "$1" ]] || return 0
  grep -E "^$2=" "$1" | tail -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//"
}
env_set() { # env_set FILE KEY VALUE (thay hoặc thêm)
  if grep -qE "^$2=" "$1"; then sed -i "s|^$2=.*|$2=$3|" "$1"; else echo "$2=$3" >>"$1"; fi
}
old() { (cd "$OLD_DIR" && docker compose "$@"); }
new() { (cd "$NEW_DIR" && docker compose "$@"); }
pg_user() { env_get "$NEW_DIR/.env" POSTGRES_USER | sed 's/^$/xenmeta/'; }
pg_pass() { env_get "$NEW_DIR/.env" POSTGRES_PASSWORD; }
web_port() { env_get "$NEW_DIR/.env" WEB_PORT | sed 's/^$/8080/'; }

old_data_volume() { # tên volume chứa DATA_DIR của bot cũ (file tool/TUT, ảnh blog)
  local cid
  cid="$(old ps -aq bot | head -1)"
  [[ -n "$cid" ]] || die "không tìm thấy container bot cũ trong $OLD_DIR"
  docker inspect -f '{{range .Mounts}}{{if eq .Destination "/app/data"}}{{.Name}}{{end}}{{end}}' "$cid"
}

# ---------------------------------------------------------------------------------------------------------------

cmd_prepare() {
  step "Chuẩn bị .env và bot.env cho stack mới ($NEW_DIR)"
  [[ -f "$OLD_DIR/.env" ]] || die "không thấy $OLD_DIR/.env (đặt OLD_DIR=... nếu bot cũ ở chỗ khác)"
  if [[ -f "$NEW_DIR/.env" ]]; then
    green ".env đã có — giữ nguyên"
  else
    local secret
    if [[ -n "$XENMETA_SECRET_KEY_FILE" ]]; then
      secret="$(tr -d '[:space:]' <"$XENMETA_SECRET_KEY_FILE")"
    else
      secret="$(openssl rand -base64 32 | tr '+/' '-_')" # khóa Fernet = base64 urlsafe của 32 byte ngẫu nhiên
    fi
    cp "$NEW_DIR/.env.example" "$NEW_DIR/.env"
    chmod 600 "$NEW_DIR/.env"
    env_set "$NEW_DIR/.env" XENMETA_ENV production
    env_set "$NEW_DIR/.env" APP_HOST "$DOMAIN"
    env_set "$NEW_DIR/.env" PUBLIC_URL "https://$DOMAIN"
    env_set "$NEW_DIR/.env" WEB_PORT 8080
    # cổng phụ cho công cụ trên máy (chỉ 127.0.0.1): tránh đụng Postgres/Redis có sẵn trên NUC
    env_set "$NEW_DIR/.env" POSTGRES_HOST_PORT 15432
    env_set "$NEW_DIR/.env" REDIS_HOST_PORT 16379
    env_set "$NEW_DIR/.env" POSTGRES_PASSWORD "$(openssl rand -hex 24)"
    env_set "$NEW_DIR/.env" REDIS_PASSWORD "$(openssl rand -hex 24)"
    env_set "$NEW_DIR/.env" XENMETA_MAIL_BACKEND disabled
    env_set "$NEW_DIR/.env" XENMETA_SECRET_KEY "$secret"
    green "Đã tạo .env (production, $DOMAIN). Mở ra xem lại nếu cần SMTP/email admin."
    red "Sao lưu XENMETA_SECRET_KEY trong .env ra chỗ an toàn: mất nó là mất mật khẩu tài khoản đã lưu."
  fi
  if [[ -f "$NEW_DIR/bot.env" ]]; then
    green "bot.env đã có — giữ nguyên"
  else
    cp "$OLD_DIR/.env" "$NEW_DIR/bot.env"
    chmod 600 "$NEW_DIR/bot.env"
    env_set "$NEW_DIR/bot.env" WEB_BASE_URL "https://$DOMAIN"
    green "Đã tạo bot.env từ .env của bot cũ (cùng BOT_TOKEN, STOCK_ENCRYPTION_KEY, ngân hàng, SePay…)."
    echo "DATABASE_URL/REDIS_URL/DATA_DIR/WEB_* trong bot.env bị docker-compose ghi đè, không cần sửa."
  fi
}

cmd_check() {
  step "Kiểm tra điều kiện"
  command -v docker >/dev/null || die "chưa có docker"
  docker compose version >/dev/null || die "chưa có docker compose v2"
  [[ -f "$OLD_DIR/docker-compose.yml" ]] || die "không thấy bot cũ ở $OLD_DIR"
  [[ -f "$NEW_DIR/.env" && -f "$NEW_DIR/bot.env" ]] || die "chưa có .env/bot.env — chạy: $0 prepare"

  local key_old key_new tok_old tok_new rev
  key_old="$(env_get "$OLD_DIR/.env" STOCK_ENCRYPTION_KEY)"
  key_new="$(env_get "$NEW_DIR/bot.env" STOCK_ENCRYPTION_KEY)"
  [[ -n "$key_old" && "$key_old" == "$key_new" ]] || die "STOCK_ENCRYPTION_KEY trong bot.env phải GIỐNG HỆT .env của bot cũ (khác là không đọc được hàng trong kho)"
  green "STOCK_ENCRYPTION_KEY khớp bot cũ"
  tok_old="$(env_get "$OLD_DIR/.env" BOT_TOKEN)"
  tok_new="$(env_get "$NEW_DIR/bot.env" BOT_TOKEN)"
  [[ "$tok_old" == "$tok_new" ]] && green "BOT_TOKEN giống bot cũ (đúng cho chuyển chính thức)" || red "BOT_TOKEN khác bot cũ — khách đang dùng bot cũ sẽ không thấy bot mới"
  [[ "$(env_get "$NEW_DIR/.env" PUBLIC_URL)" == "https://$DOMAIN" ]] || red "PUBLIC_URL trong .env không phải https://$DOMAIN"
  [[ "$(env_get "$NEW_DIR/bot.env" WEB_BASE_URL)" == "https://$DOMAIN" ]] || red "WEB_BASE_URL trong bot.env không phải https://$DOMAIN"

  old ps --status running --services | grep -qx db || die "database bot cũ không chạy (cd $OLD_DIR && docker compose up -d db)"
  rev="$(old exec -T db psql -U bot -d bot -tAc 'select version_num from alembic_version' </dev/null)"
  [[ "$rev" == "0011" ]] || die "bot cũ đang ở migration '$rev', cần 0011 (cd $OLD_DIR && git pull && docker compose up -d --build)"
  green "Bot cũ ở migration 0011"
  echo "Volume dữ liệu bot cũ: $(old_data_volume)"
  if [[ -n "$XENMETA_SQLITE" ]]; then
    [[ -f "$XENMETA_SQLITE" ]] || die "không thấy $XENMETA_SQLITE"
    [[ -n "$XENMETA_SECRET_KEY_FILE" ]] || die "chuyển dữ liệu desktop cần XENMETA_SECRET_KEY_FILE (secret.key của app desktop)"
    [[ "$(tr -d '[:space:]' <"$XENMETA_SECRET_KEY_FILE")" == "$(env_get "$NEW_DIR/.env" XENMETA_SECRET_KEY)" ]] ||
      die "XENMETA_SECRET_KEY trong .env phải bằng secret.key của app desktop"
    green "Sẽ chuyển cả dữ liệu app desktop: $XENMETA_SQLITE"
  fi
  local p
  for p in "$(env_get "$NEW_DIR/.env" POSTGRES_HOST_PORT)" "$(env_get "$NEW_DIR/.env" REDIS_HOST_PORT)" "$(web_port)"; do
    [[ -n "$p" ]] || continue
    if (ss -ltnH "sport = :$p" 2>/dev/null || true) | grep -q . && ! new ps -q 2>/dev/null | grep -q .; then
      die "cổng $p trên máy đang bị dùng — đổi trong .env (POSTGRES_HOST_PORT / REDIS_HOST_PORT / WEB_PORT)"
    fi
  done
  if new ps --status running --services 2>/dev/null | grep -qx bot; then
    red "Bot MỚI đang chạy — đã cutover rồi?"
  fi
  green "Kiểm tra xong"
}

backup_old() { # backup_old TAG -> in đường dẫn file dump
  local dir="$BACKUP_DIR/$STAMP-$1" vol
  mkdir -p "$dir"
  chmod 700 "$BACKUP_DIR" "$dir"
  old exec -T db pg_dump -U bot -d bot -Fc </dev/null >"$dir/bot.dump"
  vol="$(old_data_volume)"
  docker run --rm -v "$vol":/from:ro -v "$dir":/to alpine sh -c \
    "tar czf /to/bot-data.tgz -C /from . && chown $(id -u):$(id -g) /to/bot-data.tgz" </dev/null
  cp "$OLD_DIR/.env" "$dir/bot-old.env"
  chmod 600 "$dir"/*
  echo "$dir/bot.dump"
}

start_new_db() {
  new up -d "${BUILD[@]}" postgres redis
  new run --rm migrate </dev/null
}

load_source_dump() { # nạp dump bot cũ vào database tạm $SRC_DB của postgres mới
  local u
  u="$(pg_user)"
  new exec -T postgres psql -v ON_ERROR_STOP=1 -U "$u" -d postgres -c "DROP DATABASE IF EXISTS $SRC_DB" -c "CREATE DATABASE $SRC_DB" </dev/null
  new exec -T postgres pg_restore --no-owner --no-acl -U "$u" -d "$SRC_DB" <"$1"
}

run_import() { # run_import [--dry-run]
  local src="postgresql://$(pg_user):$(pg_pass)@postgres:5432/$SRC_DB"
  if [[ -n "$XENMETA_SQLITE" ]]; then
    new run --rm --no-deps -v "$(realpath "$XENMETA_SQLITE")":/import/xenmeta.db:ro backend \
      python -m app.cli import-xenmeta --sqlite /import/xenmeta.db "$@" </dev/null
  fi
  new run --rm --no-deps backend python -m app.cli import-shop --source "$src" "$@" </dev/null
}

copy_files() {
  local vol appvol="xenmeta_appdata" # compose project "xenmeta" (name: trong docker-compose.yml)
  vol="$(old_data_volume)"
  docker volume inspect "$appvol" >/dev/null || die "chưa có volume $appvol (chạy migrate trước)"
  docker run --rm -v "$vol":/from:ro -v "$appvol":/to alpine sh -c \
    'mkdir -p /to/shop && cp -a /from/. /to/shop/ && chown -R 10001 /to/shop && du -sh /to/shop'
}

cmd_rehearse() {
  cmd_check
  step "Backup bot cũ (chỉ đọc) — bot cũ vẫn chạy"
  local dump
  dump="$(backup_old rehearse | tail -1)"
  green "Backup: $(dirname "$dump")"
  step "Dựng database mới + nạp bản dump làm nguồn"
  start_new_db
  load_source_dump "$dump"
  step "Chạy thử chuyển dữ liệu (rollback, không ghi gì)"
  run_import --dry-run
  green "Chạy thử xong. Bảng trên phải ghi 'khớp toàn bộ'. Nếu ổn: $0 cutover"
}

cmd_cutover() {
  cmd_check
  red "Sắp: TẮT bot cũ → backup lần cuối → chuyển dữ liệu thật → bật XenMetaTool + bot mới."
  red "Khách sẽ không dùng được bot trong vài phút."
  confirm "Chuyển chính thức?"

  step "Tắt bot cũ (database cũ vẫn giữ nguyên, không bị xóa)"
  old stop bot
  step "Backup lần cuối"
  local dump
  dump="$(backup_old cutover | tail -1)"
  green "Backup: $(dirname "$dump")"
  step "Chuyển dữ liệu"
  start_new_db
  load_source_dump "$dump"
  run_import
  step "Chép file upload (tool/TUT, ảnh blog)"
  copy_files
  step "Bật XenMetaTool + bot mới"
  new --profile shop up -d "${BUILD[@]}"
  echo "Chờ backend sẵn sàng (tối đa 3 phút)…"
  local i
  for i in $(seq 1 36); do
    curl -fsS "http://127.0.0.1:$(web_port)/api/health" >/dev/null 2>&1 && break
    sleep 5
  done
  cmd_verify
  cat <<EOF

$(green "XONG phần trên NUC. Việc còn lại (làm tay):")
  1. Cloudflare Tunnel: đổi hostname $DOMAIN từ http://localhost:3400 sang http://localhost:$(web_port)
     (file config cloudflared: dòng 'service: http://localhost:3400'; hoặc Zero Trust dashboard → Tunnels → Public Hostname)
  2. SePay: KHÔNG cần đổi — đường cũ /webhook/payment/sepay vẫn nhận (chuyển tiếp sang /api/shop/webhook/payment/sepay).
  3. Tạo tài khoản admin XenMetaTool (nếu chưa chuyển dữ liệu desktop):
       cd $NEW_DIR && docker compose run --rm backend python -m app.cli create-admin --email <email>
  4. Thử: mở https://$DOMAIN, đăng nhập, vào Shop bán hàng; /start bot; nạp thử số tiền nhỏ; mở https://$DOMAIN/blog
  Có lỗi: $0 rollback
EOF
}

cmd_verify() {
  step "Kiểm tra stack mới"
  local port ok=1 code
  port="$(web_port)"
  curl -fsS "http://127.0.0.1:$port/api/health" >/dev/null && green "API: OK" || { red "API không trả lời"; ok=0; }
  code="$(curl -s -o /dev/null -w '%{http_code}' -H "Host: $DOMAIN" "http://127.0.0.1:$port/blog")"
  [[ "$code" == 200 ]] && green "/blog: 200" || { red "/blog: $code"; ok=0; }
  code="$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "Host: $DOMAIN" "http://127.0.0.1:$port/webhook/payment/sepay" -d '{}')"
  [[ "$code" == 401 ]] && green "Webhook SePay (đường cũ): đúng (401 khi thiếu key)" || { red "Webhook SePay đường cũ trả $code (mong đợi 401)"; ok=0; }
  if new ps --status running --services | grep -qx bot; then green "Bot mới: đang chạy"; else red "Bot mới không chạy"; ok=0; fi
  new logs --tail 5 bot 2>/dev/null | sed 's/^/  bot | /' || true
  [[ $ok == 1 ]] && green "Tất cả OK" || red "Có mục lỗi — xem: cd $NEW_DIR && docker compose logs backend bot"
}

cmd_rollback() {
  red "Tắt bot mới và bật lại bot cũ. Đơn/nạp tiền phát sinh trên hệ thống mới sau khi chuyển sẽ KHÔNG có ở bot cũ."
  confirm "Quay lại bot cũ?"
  new --profile shop stop bot || true
  old start bot
  green "Bot cũ đã chạy lại. Nhớ đổi Cloudflare Tunnel $DOMAIN về http://localhost:3400."
  echo "Stack XenMetaTool vẫn giữ nguyên (dữ liệu mới không bị xóa). Tắt hẳn: cd $NEW_DIR && docker compose down"
  echo "Muốn chuyển lại lần nữa: import chỉ ghi vào database trống — xóa dữ liệu stack mới trước"
  echo "  (cd $NEW_DIR && docker compose --profile shop down -v), rồi chạy lại rehearse → cutover."
}

case "${1:-}" in
  prepare) cmd_prepare ;;
  check) cmd_check ;;
  rehearse) cmd_rehearse ;;
  cutover) cmd_cutover ;;
  verify) cmd_verify ;;
  rollback) cmd_rollback ;;
  *) sed -n '2,17p' "$0"; exit 1 ;;
esac
