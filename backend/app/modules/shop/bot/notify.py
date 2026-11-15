from app.modules.shop.bot import texts
from app.modules.shop.services.notification import Notifier
from app.modules.shop.services.payment.processing import ProcessResult, ProcessStatus
from app.modules.shop.utils.formatting import esc, money


async def notify_credit(notifier: Notifier, result: ProcessResult) -> None:
    """Báo user (và người giới thiệu) sau khi nạp tiền thành công."""
    if result.status != ProcessStatus.CREDITED or result.payment is None or result.user_id is None:
        return
    await notifier.to_user(
        result.user_id,
        texts.TOPUP_SUCCESS.format(amount=money(result.payment.amount), balance=money(result.balance_after or 0))
        + (texts.TOPUP_EVENT_BONUS.format(amount=money(result.event_bonus)) if result.event_bonus else ""),
    )
    if result.referrer_id and result.referral_bonus:
        await notifier.to_user(result.referrer_id, texts.REFERRAL_BONUS.format(amount=money(result.referral_bonus)))


async def notify_unmatched(notifier: Notifier, result: ProcessResult) -> None:
    if result.status != ProcessStatus.UNMATCHED or result.payment is None:
        return
    p = result.payment
    await notifier.to_admins(
        f"⚠️ Nhận <b>{money(p.amount)}</b> nhưng không khớp user (#{p.id}).\n"
        f"Nội dung: <i>{esc(p.content[:200])}</i>\n"
        f"Gán tay: <code>/assign {p.id} USER_ID</code>"
    )
