from aiogram.fsm.state import State, StatesGroup


class Checkout(StatesGroup):
    entering_qty = State()
    confirming = State()
    entering_coupon = State()


class TopUp(StatesGroup):
    entering_amount = State()
    entering_usdt = State()


class AdminCategory(StatesGroup):
    name = State()
    rename = State()


class AdminProduct(StatesGroup):
    name = State()
    price = State()
    description = State()
    edit_value = State()


class AdminStock(StatesGroup):
    waiting_content = State()


class AdminBroadcast(StatesGroup):
    waiting_message = State()
    confirming = State()


class AdminDeliver(StatesGroup):
    waiting_content = State()


class WarrantyClaimForm(StatesGroup):
    reason = State()


class AdminEmoji(StatesGroup):
    waiting = State()
