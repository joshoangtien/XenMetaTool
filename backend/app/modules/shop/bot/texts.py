"""Toàn bộ chuỗi hiển thị cho người dùng (tiếng Việt). Gom một chỗ để dễ sửa / đa ngôn ngữ sau này."""

# --- Menu chính (reply keyboard) ---
BTN_SHOP = "🛍 Mua hàng"
BTN_TOPUP = "💰 Nạp tiền"
BTN_ACCOUNT = "👤 Tài khoản"
BTN_ORDERS = "📦 Đơn hàng"
BTN_SUPPORT = "☎️ Hỗ trợ"
BTN_GAME = "🎡 Vòng quay"
BTN_CHECKIN = "📅 Điểm danh"
BTN_REFER = "🤝 Giới thiệu"
BTN_ADMIN = "🛠 Quản trị"

BTN_BACK = "« Quay lại"
BTN_CANCEL = "✖️ Hủy"
BTN_CLOSE = "✖️ Đóng"

WELCOME = (
    "👋 Chào <b>{name}</b>!\n\n"
    "Đây là shop tài nguyên MMO với <b>giao hàng tự động 24/7</b>.\n"
    "Chọn chức năng ở menu bên dưới để bắt đầu."
)
BANNED = "⛔️ Tài khoản của bạn đã bị khóa. Liên hệ hỗ trợ nếu có nhầm lẫn."
THROTTLED = "⏳ Thao tác quá nhanh, chờ một chút nhé."
UNKNOWN = "Mình chưa hiểu yêu cầu này. Dùng menu bên dưới nhé 👇"
ERROR = "⚠️ Có lỗi xảy ra, vui lòng thử lại sau."
CANCELLED = "Đã hủy."

# --- Shop ---
SHOP_TITLE = "🛍 <b>Cửa hàng</b>\nChọn sản phẩm hoặc danh mục:"
SHOP_EMPTY = "Hiện chưa có sản phẩm nào. Quay lại sau nhé!"
CATEGORY_TITLE = "📂 <b>{name}</b>\nChọn sản phẩm:"
CATEGORY_EMPTY = "Danh mục này hiện chưa có sản phẩm."
PRODUCT_DETAIL = (
    "📦 <b>{name}</b>\n\n"
    "{description}"
    "💵 Giá: <b>{price}</b>\n"
    "📊 Còn: <b>{stock}</b>\n"
    "🛡 Bảo hành: <b>{warranty}</b>\n"
    "{qty_line}"
)
STOCK_MANUAL = "Đặt hàng (giao tay)"
ASK_QTY = "Nhập số lượng muốn mua ({min_qty} – {max_qty}):"
INVALID_NUMBER = "Vui lòng nhập một số hợp lệ."
CONFIRM_ORDER = (
    "🧾 <b>Xác nhận đơn hàng</b>\n\n"
    "Sản phẩm: <b>{name}</b>\n"
    "Số lượng: <b>{qty}</b>\n"
    "Đơn giá: {unit_price}\n"
    "{discount_line}"
    "Thành tiền: <b>{total}</b>\n\n"
    "Số dư hiện tại: {balance}"
)
DISCOUNT_LINE = "Mã giảm giá ({code}): -{discount}\n"
SALE_LINE = "🔥 Flash sale -{percent}%: -{discount}\n"
SALE_BANNER = "🔥 <b>Flash sale -{percent}%</b> đang diễn ra!"
BTN_CONFIRM = "✅ Xác nhận mua"
BTN_COUPON = "🎟 Nhập mã giảm giá"
ASK_COUPON = "Nhập mã giảm giá:"
COUPON_APPLIED = "✅ Đã áp dụng mã giảm giá."
BTN_TOPUP_INLINE = "💰 Nạp thêm"
BTN_PAY_WALLET = "💰 Thanh toán bằng số dư"
BTN_PAY_WALLET_BAL = "💰 Thanh toán bằng số dư ({balance})"
BTN_PAY_QR = "💳 Thanh toán QR"
PAY_CHOOSE = "\n\nChọn cách thanh toán 👇"
ERR_WALLET_SHORT = "Số dư {balance} chưa đủ {total} (thiếu {short}). Chọn 💳 Thanh toán QR hoặc nạp thêm tiền."

ERR_PRODUCT_UNAVAILABLE = "❌ Sản phẩm không còn bán."
ERR_OUT_OF_STOCK = "❌ Không đủ hàng, hiện chỉ còn <b>{available}</b>."
ERR_INSUFFICIENT = "❌ Số dư không đủ. Cần <b>{required}</b>, bạn đang có <b>{balance}</b>."
ERR_QTY = "❌ Số lượng phải từ {min_qty} đến {max_qty}."
ERR_SESSION_EXPIRED = "Phiên mua hàng đã hết hạn, vui lòng chọn lại sản phẩm."

ORDER_SUCCESS = (
    "✅ <b>Mua hàng thành công!</b>\n\n"
    "Mã đơn: <code>{code}</code>\n"
    "Sản phẩm: {name} × {qty}\n"
    "Thanh toán: {total}\n"
    "Số dư còn lại: {balance}"
)
ORDER_PENDING = (
    "🕐 <b>Đặt hàng thành công!</b>\n\n"
    "Mã đơn: <code>{code}</code>\n"
    "Sản phẩm: {name} × {qty}\n"
    "Thanh toán: {total}\n\n"
    "Đơn sẽ được admin xử lý và giao sớm nhất."
)
DELIVERY_HEADER = "📦 Hàng của đơn <code>{code}</code>:\n\n"
DELIVERY_FILE_CAPTION = "📦 Hàng của đơn <code>{code}</code> ({count} dòng)"
DELIVERY_FILE_ITEM = "📦 Hàng của đơn <code>{code}</code>"
DELIVERY_FILE_BUNDLE = "📦 Hàng của đơn <code>{code}</code> ({count} file trong zip)"
DELIVERY_NOTE = "📄 <b>Nội dung đơn {code}</b>\n\n{note}"
DELIVERY_FILE = "📎 File của đơn <code>{code}</code>"
DELIVERY_FILE_MISSING = (
    "⚠️ File của sản phẩm tạm thời chưa có, admin đã được báo. Bạn tải lại sau trong 📦 Đơn hàng nhé."
)
STOCK_DIGITAL = "∞ (nội dung số)"
STOCK_LICENSE = "∞ (key XenMetaTool, giao ngay)"
BTN_BUY_ONE = "🛒 Mua"
BTN_BUY_NOW = "🛒 Mua ngay"
BTN_QTY = "Số lượng: {qty} ✏️"

# --- Đơn hàng ---
ORDERS_TITLE = "📦 <b>Đơn hàng của bạn</b> (trang {page}/{pages})"
ORDERS_EMPTY = "Bạn chưa có đơn hàng nào."
ORDER_DETAIL = (
    "🧾 <b>Đơn {code}</b>\n\n"
    "Sản phẩm: {name}\n"
    "Số lượng: {qty}\n"
    "Tổng: {total}\n"
    "Trạng thái: {status}\n"
    "Thời gian: {created}"
)
BTN_DOWNLOAD = "📥 Tải lại hàng"
ORDER_STATUS = {
    "awaiting_payment": "💳 Chờ thanh toán",
    "pending": "🕐 Chờ xử lý",
    "completed": "✅ Hoàn thành",
    "cancelled": "❌ Đã hủy",
    "expired": "⌛ Hết hạn",
}
ORDER_NOT_FOUND = "Không tìm thấy đơn hàng."

# --- Tài khoản ---
ACCOUNT_INFO = (
    "👤 <b>Tài khoản</b>\n\nID: <code>{id}</code>\nTên: {name}\nSố dư: <b>{balance}</b>\nTổng đơn: {orders}\n{referral}"
)
REFERRAL_INFO = (
    "\n🤝 <b>Giới thiệu bạn bè</b> — nhận <b>{percent}%</b> mỗi lần người được giới thiệu nạp tiền.\n"
    "Đã giới thiệu: {count}\n"
    "Link: <code>{link}</code>\n"
)
TX_HISTORY_TITLE = "\n🧾 <b>Biến động số dư gần đây</b>\n"
TX_TYPES = {
    "topup": "Nạp tiền",
    "purchase": "Mua hàng",
    "refund": "Hoàn tiền",
    "referral": "Hoa hồng",
    "admin_adjust": "Điều chỉnh",
    "game_cost": "Lượt quay",
    "game_prize": "Trúng thưởng",
    "event_bonus": "Khuyến mãi",
    "warranty_refund": "Hoàn bảo hành",
    "checkin": "Điểm danh",
}

# --- Nạp tiền ---
TOPUP_CHOOSE = "💰 <b>Nạp tiền vào tài khoản</b>\n\nChọn số tiền hoặc nhập số khác (tối thiểu {min}):"
TOPUP_ASK_AMOUNT = "Nhập số tiền muốn nạp (vd: 50000, 100k). Tối thiểu {min}:"
TOPUP_MIN = "Số tiền tối thiểu là {min}."
TOPUP_OTHER = "✏️ Số khác"
TOPUP_INFO = (
    "🏦 <b>Chuyển khoản ngân hàng</b>\n\n"
    "Số tiền: <b>{amount}</b>\n"
    "Số TK: <code>{account_no}</code>\n"
    "Chủ TK: <b>{account_name}</b>\n"
    "Nội dung: <code>{memo}</code>\n\n"
    "⚠️ Nhập <b>đúng nội dung</b> để được cộng tiền tự động trong 1–3 phút.\n"
    "Chuyển khác số tiền vẫn được cộng đúng số đã chuyển."
)
TOPUP_DISABLED = "Hiện chưa mở nạp tự động. Liên hệ hỗ trợ để được nạp tiền: {support}"
TOPUP_SUCCESS = "✅ Nạp thành công <b>{amount}</b>.\nSố dư mới: <b>{balance}</b>"
TOPUP_EVENT_BONUS = "\n🎉 Khuyến mãi nạp: tặng thêm <b>{amount}</b> (đã cộng)"
REFERRAL_BONUS = "🎁 Bạn nhận <b>{amount}</b> hoa hồng giới thiệu."

# --- Hỗ trợ ---
SUPPORT = "☎️ Cần hỗ trợ? Liên hệ: {support}"
SUPPORT_NONE = "☎️ Hiện chưa có kênh hỗ trợ."

MENU_BUTTONS = frozenset(
    {BTN_SHOP, BTN_TOPUP, BTN_ACCOUNT, BTN_ORDERS, BTN_SUPPORT, BTN_ADMIN, BTN_GAME, BTN_CHECKIN, BTN_REFER}
)

# --- Mini game ---
GAME_CLOSED = "🎡 Vòng quay đang tạm đóng, quay lại sau nhé!"
GAME_INTRO = (
    "🎡 <b>Vòng quay may mắn</b>\n\n"
    "Lượt còn lại hôm nay: <b>{left}/{per_day}</b>\n"
    "Giá mỗi lượt: <b>{cost}</b>\n\n"
    "🏆 <b>Giải thưởng</b>\n{prizes}"
)
GAME_SPIN_BTN = "🎯 Quay ngay"
GAME_SPINNING = "🎡 Đang quay"
GAME_WIN = "🎉 Chúc mừng! Bạn trúng <b>{label}</b> (+{amount})\nSố dư: <b>{balance}</b>\nLượt còn lại: {left}"
GAME_LOSE = "🍀 <b>{label}</b>\nSố dư: <b>{balance}</b>\nLượt còn lại: {left}"

# --- Thanh toán từng đơn bằng chuyển khoản ---
QR_ORDER = (
    "💳 <b>Thanh toán đơn {code}</b>\n\n"
    "Sản phẩm: {name} × {qty}\n"
    "Số tiền: <b>{total}</b>\n"
    "Số TK: <code>{account_no}</code>\n"
    "Chủ TK: <b>{account_name}</b>\n"
    "Nội dung: <code>{code}</code>\n\n"
    "⏳ Thanh toán trong <b>{minutes} phút</b> (trước {deadline}), quá hạn đơn <b>tự hủy</b>.\n"
    "Quét QR hoặc chuyển <b>đúng số tiền và nội dung</b> — bot tự giao hàng ngay khi nhận được tiền."
)
QR_RECEIVED = "💳 Đã nhận <b>{amount}</b> cho đơn <code>{code}</code>."
QR_SHORT = (
    "💳 Đã nhận <b>{amount}</b> cho đơn <code>{code}</code> nhưng còn thiếu <b>{short}</b>.\n"
    "Số tiền đã vào ví. Chuyển thêm {short} với cùng nội dung <code>{code}</code> "
    "(hoặc nạp ví rồi bấm Trả bằng số dư) để hoàn tất."
)
QR_LATE = (
    "💳 Đã nhận <b>{amount}</b> (nội dung <code>{code}</code>) nhưng đơn không còn chờ thanh toán.\n"
    "Số tiền đã được cộng vào ví — số dư: <b>{balance}</b>. Bạn có thể mua lại bằng số dư."
)
QR_EXPIRED = (
    "⌛ Đơn <code>{code}</code> đã hết hạn thanh toán, hàng được trả lại kho. Nếu đã chuyển khoản, tiền sẽ vào ví."
)
QR_CANCELLED = "Đã hủy đơn <code>{code}</code>."
BTN_SHOW_QR = "📷 Xem lại QR"

# --- Binance Pay (USDT) ---
BTN_PAY_BINANCE = "🟡 Thanh toán USDT (Binance Pay)"
BTN_TOPUP_BINANCE = "🟡 Nạp USDT (Binance Pay)"
BTN_BINANCE_CHECK = "✅ Tôi đã chuyển"
BINANCE_TOPUP_CHOOSE = (
    "🟡 <b>Nạp USDT qua Binance Pay</b>\n\n"
    "Tỷ giá: <b>1 USDT = {rate}</b>\n"
    "Chọn số USDT muốn nạp hoặc nhập số khác (tối thiểu {min} USDT):"
)
BINANCE_ASK_AMOUNT = "Nhập số USDT muốn nạp, vd <code>15</code> hoặc <code>12.5</code> (tối thiểu {min} USDT):"
BINANCE_BAD_AMOUNT = "Số USDT không hợp lệ (tối đa 2 chữ số lẻ, từ {min} đến {max} USDT)."
BINANCE_INVOICE = (
    "🟡 <b>Thanh toán qua Binance Pay</b>\n"
    "{title}\n\n"
    "1️⃣ Mở app Binance → <b>Pay</b> → <b>Gửi</b>\n"
    "2️⃣ Gửi tới Pay ID: <code>{pay_id}</code>\n"
    "3️⃣ Số tiền: <code>{usdt}</code> <b>USDT</b> — chuyển <b>ĐÚNG</b> số này\n"
    "4️⃣ Ghi chú (nếu có ô ghi chú): <code>{code}</code>\n\n"
    "⏳ Hạn thanh toán: <b>{deadline}</b> ({minutes} phút)\n"
    "Bot tự xác nhận trong khoảng 30 giây sau khi tiền tới.\n"
    "⚠️ Sai số tiền và không ghi chú thì phải liên hệ hỗ trợ để cộng tay."
)
BINANCE_TITLE_TOPUP = "Nạp ví: nhận <b>{vnd}</b> ({usdt} USDT × {rate})"
BINANCE_TITLE_ORDER = "Đơn <code>{code}</code>: {name} × {qty} — <b>{total}</b>"
BINANCE_CHECKING = "Chưa thấy giao dịch. Bot vẫn tự kiểm tra mỗi {seconds} giây, có tiền sẽ báo ngay."
BINANCE_CANCELLED = "Đã hủy hóa đơn nạp USDT."
BINANCE_UNAVAILABLE = "Thanh toán Binance Pay đang tạm tắt."
BTN_CANCEL_ORDER = "✖️ Hủy đơn"

# --- Bảo hành ---
WARRANTY_ACTIVE = "🛡 Bảo hành: {label} — còn đến <b>{until}</b>"
WARRANTY_LIFETIME = "🛡 Bảo hành: <b>Trọn đời</b>"
WARRANTY_EXPIRED = "🛡 Bảo hành: {label} — <i>đã hết hạn</i>"
WARRANTY_NOT_STARTED = "🛡 Bảo hành: {label} (tính từ lúc giao hàng)"
WARRANTY_NONE = "🛡 Không bảo hành"
BTN_WARRANTY = "🛡 Yêu cầu bảo hành"
WARRANTY_ASK = (
    "🛡 <b>Yêu cầu bảo hành đơn {code}</b>\n\n"
    "Mô tả lỗi (vd: acc nào die, checkpoint, sai pass…). Có thể gửi <b>ảnh chụp màn hình</b> kèm chú thích."
)
WARRANTY_SENT = "✅ Đã gửi yêu cầu bảo hành <b>#{id}</b> cho đơn <code>{code}</code>. Admin sẽ xử lý sớm nhất."
WARRANTY_NEED_TEXT = "Vui lòng mô tả lỗi bằng chữ (hoặc ảnh kèm chú thích)."
CLAIM_STATUS = {
    "open": "⏳ Đang chờ xử lý",
    "replaced": "🔁 Đã đổi hàng",
    "refunded": "💸 Đã hoàn tiền",
    "rejected": "✖️ Từ chối",
}
CLAIM_LINE = "• Yêu cầu #{id}: {status}"
WARRANTY_REPLACED = "🔁 <b>Bảo hành #{id}</b> (đơn <code>{code}</code>): đã đổi hàng cho bạn."
WARRANTY_REFUNDED = (
    "💸 <b>Bảo hành #{id}</b> (đơn <code>{code}</code>): đã hoàn <b>{amount}</b> vào ví. Số dư: <b>{balance}</b>"
)
WARRANTY_REJECTED = "✖️ <b>Bảo hành #{id}</b> (đơn <code>{code}</code>) bị từ chối.\nLý do: {note}"

# --- Điểm danh ---
CHECKIN_OK = (
    "📅 <b>Điểm danh thành công!</b>\n\n"
    "🎁 +<b>{amount}</b> vào ví\n"
    "🔥 Chuỗi: <b>{streak} ngày</b> liên tiếp\n"
    "💰 Số dư: <b>{balance}</b>\n\n"
    "Mai quay lại nhận <b>{next_reward}</b> (bỏ 1 ngày là chuỗi về 1)."
)
CHECKIN_DONE = (
    "📅 Hôm nay bạn đã điểm danh rồi.\n"
    "🔥 Chuỗi hiện tại: <b>{streak} ngày</b>\n"
    "Mai quay lại nhận <b>{next_reward}</b> nhé!"
)
CHECKIN_OFF = "📅 Điểm danh đang tạm tắt."

# --- Giới thiệu ---
REFER_INFO = (
    "🤝 <b>Giới thiệu bạn bè</b>\n\n"
    "Gửi link cho bạn bè. {rule}\n"
    "{welcome}"
    "\n🔗 Link của bạn:\n<code>{link}</code>\n\n"
    "👥 Đã mời: <b>{count}</b> người\n"
    "💰 Hoa hồng đã nhận: <b>{earned}</b>"
)
REFER_RULE_PURCHASE = "Mỗi <b>đơn mua thành công</b> của người bạn mời, bạn nhận <b>{percent}%</b> giá trị đơn vào ví"
REFER_RULE_TOPUP = "Mỗi lần người bạn mời <b>nạp tiền</b>, bạn nhận <b>{percent}%</b> số tiền đó vào ví"
REFER_WINDOW = " trong <b>{days} ngày</b> đầu kể từ khi họ tham gia"
REFER_MIN = " (đơn từ {min} trở lên)"
REFER_WELCOME = "🎁 Bạn bè vào bằng link của bạn được tặng mã <b>giảm {percent}%</b> cho đơn đầu tiên.\n"
WELCOME_COUPON = (
    "🎁 <b>Quà chào mừng!</b> Bạn được tặng mã giảm <b>{percent}%</b> cho 1 đơn hàng: <code>{code}</code>\n"
    "Mã tự áp vào đơn đầu tiên của bạn, hạn dùng đến <b>{until}</b>."
)
COUPON_AUTO = "🎁 Đã tự áp mã chào mừng"
REFER_OFF = "🤝 Chương trình giới thiệu đang tạm tắt."
REFER_SHARE_TEXT = "Shop tài nguyên MMO giao hàng tự động 24/7, vào xem thử nhé!"
BTN_SHARE = "📤 Chia sẻ link"

# ---------------- XenMetaTool: key nâng cấp & liên kết tài khoản ----------------
BTN_ACTIVATE_KEY = "⚡ Kích hoạt key vào tài khoản XenMeta"
BTN_UNLINK = "🔓 Gỡ liên kết XenMeta"
LICENSE_PROMPT = (
    "🔑 Đơn <code>{code}</code> là key nâng cấp <b>XenMetaTool</b>.\n"
    "• Đã liên kết tài khoản: bấm nút bên dưới để kích hoạt ngay.\n"
    "• Hoặc mở XenMetaTool → <b>Key nâng cấp</b> → dán key để kích hoạt (dùng cho tài khoản khác cũng được)."
)
LICENSE_NOT_LINKED = (
    "🔗 Bạn chưa liên kết tài khoản XenMetaTool.\n\n"
    "Mở XenMetaTool → <b>Hồ sơ</b> → <b>Liên kết Telegram</b>, bấm mở bot là xong. "
    "Hoặc dán key vào mục <b>Key nâng cấp</b> trong XenMetaTool."
)
LICENSE_ALL_USED = "Các key của đơn này đều đã được kích hoạt/thu hồi."
LICENSE_ACTIVATED = (
    "✅ Đã kích hoạt key <code>{key}</code> cho <b>{email}</b>.\n"
    "Gói hiện tại: <b>{plan}</b> — {until}.\n"
    "Đăng nhập lại XenMetaTool (hoặc chờ vài giây) để thấy gói mới."
)
LICENSE_LIFETIME = "không hết hạn"
LICENSE_UNTIL = "hết hạn {date}"
LINK_OK = (
    "✅ Đã liên kết Telegram với tài khoản XenMetaTool <b>{email}</b>.\n"
    "Key mua ở đây có thể kích hoạt thẳng vào tài khoản này."
)
LINK_INFO = "\n🔗 <b>XenMetaTool</b>: {email} · gói <b>{plan}</b>\n"
LINK_NONE = "\n🔗 <b>XenMetaTool</b>: chưa liên kết (XenMetaTool → Hồ sơ → Liên kết Telegram)\n"
UNLINK_OK = "Đã gỡ liên kết tài khoản XenMetaTool."
