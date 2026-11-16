import enum


class DeliveryType(enum.StrEnum):
    STOCK = "stock"  # giao tự động từ kho
    MANUAL = "manual"  # admin xử lý và giao tay
    DIGITAL = "digital"  # nội dung cố định (tool/TUT): ai mua cũng nhận cùng 1 nội dung, không giới hạn
    LICENSE = "license"  # key nâng cấp XenMetaTool: mỗi đơn sinh key mới (gói + số ngày cấu hình trên sản phẩm)


class StockStatus(enum.StrEnum):
    AVAILABLE = "available"
    RESERVED = "reserved"  # đang giữ cho đơn chờ chuyển khoản
    SOLD = "sold"


class OrderStatus(enum.StrEnum):
    AWAITING_PAYMENT = "awaiting_payment"  # đã giữ hàng, chờ khách chuyển khoản
    PENDING = "pending"  # đã thanh toán, chờ admin giao (manual)
    COMPLETED = "completed"
    CANCELLED = "cancelled"  # admin/khách hủy (đã thanh toán thì được hoàn tiền)
    EXPIRED = "expired"  # quá hạn chuyển khoản, hàng đã trả về kho


class TransactionType(enum.StrEnum):
    TOPUP = "topup"
    PURCHASE = "purchase"
    REFUND = "refund"
    REFERRAL = "referral"
    ADMIN_ADJUST = "admin_adjust"
    WARRANTY_REFUND = "warranty_refund"
    CHECKIN = "checkin"
    GAME_COST = "game_cost"
    GAME_PRIZE = "game_prize"
    EVENT_BONUS = "event_bonus"


class PaymentStatus(enum.StrEnum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


class EventType(enum.StrEnum):
    SALE = "sale"  # giảm % giá sản phẩm (toàn shop hoặc 1 danh mục)
    TOPUP_BONUS = "topup_bonus"  # tặng thêm % khi nạp tiền


class WarrantyUnit(enum.StrEnum):
    NONE = "none"
    HOUR = "hour"
    DAY = "day"
    MONTH = "month"
    YEAR = "year"
    LIFETIME = "lifetime"  # bảo hành trọn đời (full)


class ClaimStatus(enum.StrEnum):
    OPEN = "open"  # chờ admin xử lý
    REPLACED = "replaced"  # đã đổi hàng
    REFUNDED = "refunded"  # đã hoàn tiền
    REJECTED = "rejected"  # từ chối
