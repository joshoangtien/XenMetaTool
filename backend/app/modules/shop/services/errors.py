class ServiceError(Exception):
    """Lỗi nghiệp vụ — có thể hiển thị thông điệp cho người dùng."""


class UserNotFound(ServiceError):
    pass


class ProductUnavailable(ServiceError):
    pass


class InvalidQuantity(ServiceError):
    def __init__(self, min_qty: int, max_qty: int) -> None:
        super().__init__(f"Số lượng phải từ {min_qty} đến {max_qty}")
        self.min_qty = min_qty
        self.max_qty = max_qty


class OutOfStock(ServiceError):
    def __init__(self, available: int) -> None:
        super().__init__(f"Không đủ hàng, chỉ còn {available}")
        self.available = available


class InsufficientBalance(ServiceError):
    def __init__(self, balance: int, required: int) -> None:
        super().__init__("Số dư không đủ")
        self.balance = balance
        self.required = required


class CouponInvalid(ServiceError):
    pass


class OrderStateError(ServiceError):
    pass
