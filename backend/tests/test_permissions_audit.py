"""Rà quyền: mọi API phải đòi quyền cụ thể (require_permission), trừ danh sách có chủ ý dưới đây.

Thêm route mới mà quên gắn quyền -> test này đỏ. Nếu route đó THỰC SỰ không cần quyền (công khai hoặc
chỉ thao tác trên chính tài khoản của người đăng nhập), thêm vào ALLOWED kèm lý do.
"""

from app.main import app

# (method, path) -> lý do không cần quyền cụ thể
ALLOWED = {
    # công khai
    ("GET", "/api/health"): "healthcheck",
    ("GET", "/api/auth/config"): "cấu hình màn đăng nhập",
    ("POST", "/api/auth/login"): "đăng nhập",
    ("POST", "/api/auth/logout"): "đăng xuất",
    ("POST", "/api/auth/refresh"): "làm mới phiên",
    ("POST", "/api/auth/register"): "đăng ký",
    ("POST", "/api/auth/password/forgot"): "quên mật khẩu",
    ("POST", "/api/auth/password/reset"): "đặt lại mật khẩu bằng mã",
    ("POST", "/api/auth/email/verify"): "xác minh email bằng mã",
    ("GET", "/api/mail/shared"): "hộp thư chia sẻ, xác thực bằng token chia sẻ",
    ("GET", "/api/mail/shared/messages"): "như trên",
    ("GET", "/api/mail/shared/messages/{message_id}"): "như trên",
    ("POST", "/api/mail/shared/refresh"): "như trên",
    ("POST", "/api/workflows/hooks/{key}"): "webhook workflow, xác thực bằng khóa bí mật",
    ("POST", "/api/shop/webhook/payment/{provider}"): "webhook thanh toán, xác thực bằng API key cổng",
    ("GET", "/blog"): "blog công khai",
    ("GET", "/blog/"): "blog công khai",
    ("GET", "/blog/{slug}"): "bài blog (riêng tư/mật khẩu do trang tự kiểm tra)",
    ("POST", "/blog/{slug}"): "mở khóa bài có mật khẩu",
    ("GET", "/media/{name}"): "ảnh blog",
    # đã đăng nhập, chỉ trên chính tài khoản mình
    ("GET", "/api/auth/me"): "hồ sơ của mình",
    ("PATCH", "/api/auth/me"): "sửa hồ sơ của mình",
    ("POST", "/api/auth/password/change"): "đổi mật khẩu của mình",
    ("POST", "/api/auth/email/resend"): "gửi lại email xác minh của mình",
    ("GET", "/api/auth/sessions"): "phiên đăng nhập của mình",
    ("DELETE", "/api/auth/sessions/{session_id}"): "đăng xuất một phiên của mình",
    ("POST", "/api/auth/sessions/revoke-others"): "đăng xuất các phiên khác của mình",
    ("GET", "/api/licenses/plans"): "danh sách gói",
    ("POST", "/api/licenses/redeem"): "kích hoạt key cho chính mình",
    ("GET", "/api/shop/account-link"): "liên kết Telegram của mình",
    ("POST", "/api/shop/account-link"): "như trên",
    ("DELETE", "/api/shop/account-link"): "như trên",
    ("GET", "/api/system/info"): "phiên bản + module đang bật (để giao diện ẩn menu)",
    ("GET", "/api/events"): "luồng realtime; từng sự kiện được lọc theo event_permissions",
}


def _contexts():
    for r in app.routes:
        if type(r).__name__ == "_IncludedRouter":
            yield from r.effective_route_contexts()
        elif hasattr(r, "dependant"):
            yield r


def _perms(dep, out: set[str]) -> set[str]:
    out.update(getattr(dep.call, "required_permissions", ()) or ())
    for d in dep.dependencies:
        _perms(d, out)
    return out


def test_every_route_requires_a_permission_or_is_allowlisted():
    missing, seen = [], set()
    for c in _contexts():
        for method in c.methods or ():
            if method == "HEAD":
                continue
            seen.add((method, c.path))
            if not _perms(c.dependant, set()) and (method, c.path) not in ALLOWED:
                missing.append(f"{method} {c.path}")
    assert not missing, (
        "API chưa kiểm tra quyền (gắn require_permission hoặc thêm vào ALLOWED kèm lý do):\n"
        + "\n".join(sorted(missing))
    )
    stale = sorted(f"{m} {p}" for m, p in ALLOWED if (m, p) not in seen)
    assert not stale, f"ALLOWED có route không còn tồn tại: {stale}"
