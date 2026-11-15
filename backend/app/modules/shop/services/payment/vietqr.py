"""VietQR (chuẩn EMVCo của NAPAS): tự tạo mã QR chuyển khoản, không phụ thuộc dịch vụ bên ngoài."""

import io
import unicodedata
from urllib.parse import quote

import segno

_GUID = "A000000727"  # định danh NAPAS
_SERVICE_TO_ACCOUNT = "QRIBFTTA"  # chuyển nhanh tới số tài khoản


def _tlv(tag: str, value: str) -> str:
    if len(value) > 99:
        raise ValueError(f"Trường {tag} quá dài")
    return f"{tag}{len(value):02d}{value}"


def crc16_ccitt(data: str) -> str:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) — checksum bắt buộc của EMVCo QR."""
    crc = 0xFFFF
    for byte in data.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return f"{crc:04X}"


def _ascii(text: str, limit: int) -> str:
    """Nội dung chuyển khoản: bỏ dấu, chỉ giữ ký tự an toàn (nhiều ngân hàng từ chối ký tự đặc biệt)."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(c for c in text if c.isalnum() or c == " ")[:limit].strip()


def build_payload(bank_bin: str, account_no: str, amount: int | None, memo: str) -> str:
    beneficiary = _tlv("00", bank_bin.strip()) + _tlv("01", account_no.strip())
    merchant = _tlv("00", _GUID) + _tlv("01", beneficiary) + _tlv("02", _SERVICE_TO_ACCOUNT)
    parts = [
        _tlv("00", "01"),  # payload format
        _tlv("01", "12" if amount else "11"),  # 12 = QR động (có số tiền)
        _tlv("38", merchant),
        _tlv("53", "704"),  # VND
    ]
    if amount:
        parts.append(_tlv("54", str(int(amount))))
    parts.append(_tlv("58", "VN"))
    memo = _ascii(memo, 50)
    if memo:
        parts.append(_tlv("62", _tlv("08", memo)))
    body = "".join(parts) + "6304"
    return body + crc16_ccitt(body)


def render_png(payload: str, scale: int = 10) -> bytes:
    qr = segno.make(payload, error="m", micro=False)
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=scale, border=4, dark="#000000", light="#ffffff")
    return buf.getvalue()


def qr_png(bank_bin: str, account_no: str, amount: int | None, memo: str) -> bytes:
    return render_png(build_payload(bank_bin, account_no, amount, memo))


def vietqr_image_url(
    bank_bin: str, account_no: str, amount: int | None, add_info: str, account_name: str | None = None
) -> str:
    """Ảnh QR từ img.vietqr.io (dự phòng / dùng cho web)."""
    params = [f"addInfo={quote(add_info)}"]
    if amount:
        params.append(f"amount={amount}")
    if account_name:
        params.append(f"accountName={quote(account_name)}")
    return f"https://img.vietqr.io/image/{bank_bin}-{account_no}-compact2.png?{'&'.join(params)}"


def topup_memo(prefix: str, user_id: int) -> str:
    return f"{prefix}{user_id}"
