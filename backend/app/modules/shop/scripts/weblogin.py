"""In link đăng nhập trang quản trị web (dùng khi không nhắn được bot).

python -m app.scripts.weblogin [admin_id]
"""

import sys

from app.modules.shop.config import get_settings
from app.modules.shop.web.auth import make_login_link


def main() -> None:
    settings = get_settings()
    if not settings.admin_ids:
        sys.exit("Chưa cấu hình ADMIN_IDS")
    admin_id = int(sys.argv[1]) if len(sys.argv) > 1 else settings.admin_ids[0]
    if admin_id not in settings.admin_ids:
        sys.exit(f"{admin_id} không nằm trong ADMIN_IDS")
    print(make_login_link(settings, admin_id))
    print("Link dùng một lần, hết hạn sau 10 phút.", file=sys.stderr)


if __name__ == "__main__":
    main()
