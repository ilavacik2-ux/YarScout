from __future__ import annotations
from datetime import datetime, timedelta, timezone
from html import escape
import urllib.parse
from aiogram import Router, F
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
    WebAppInfo
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from .storage import BotStorage, MAX_DEVICES_PER_USER, PLANS, RadarLimitReached, TrialExpired
from .config import WEB_APP_URL
from core.models import valid_avito_url

router = Router()
MOSCOW_TIME = timezone(timedelta(hours=3))


def greeting(name, hour):
    if 5 <= hour < 12:
        salutation = "Доброе утро"
    elif 12 <= hour < 18:
        salutation = "Добрый день"
    elif 18 <= hour < 23:
        salutation = "Добрый вечер"
    else:
        salutation = "Доброй ночи"
    return f"{salutation}, {escape(name)}!" if name else f"{salutation}!"


def account_dates(info):
    lines = []
    if info.get("created_at"):
        registered = datetime.fromtimestamp(info["created_at"], MOSCOW_TIME)
        lines.append(f"Регистрация · {registered:%d.%m.%Y %H:%M} МСК")
    plan = info["plan"]
    if plan["status"] == "expired":
        lines.append("Подписка завершена. Выберите тариф, чтобы включить радары.")
    elif plan["status"] == "trial":
        deadline = datetime.fromtimestamp(plan["trial_ends_at"], MOSCOW_TIME)
        days_left = plan.get("days_left")
        suffix = f" ({days_left} дн.)" if days_left is not None else ""
        lines.append(f"Пробный период до {deadline:%d.%m.%Y %H:%M} МСК{suffix}")
    elif plan["status"] == "paid" and plan.get("plan_expires_at"):
        deadline = datetime.fromtimestamp(plan["plan_expires_at"], MOSCOW_TIME)
        days_left = plan.get("days_left")
        suffix = f" · осталось {days_left} дн." if days_left is not None else ""
        auto = " · автопродление вкл." if plan.get("auto_renew") else ""
        lines.append(f"Оплачено до {deadline:%d.%m.%Y}{suffix}{auto}")
    return "\n".join(lines)


async def active_account(event, storage: BotStorage):
    uid = event.from_user.id if event.from_user else None
    return uid is not None and (not storage.user_exists(uid) or storage.is_user_active(uid))


router.message.filter(active_account)
router.callback_query.filter(active_account)


class AddSearchStates(StatesGroup):
    waiting_for_url = State()
    waiting_for_name = State()
    waiting_for_words = State()
    waiting_for_shops = State()


class PromoStates(StatesGroup):
    waiting_for_code = State()


def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔍 Новый радар", callback_data="btn_add_search"),
             InlineKeyboardButton(text="📋 Мои радары", callback_data="btn_my_searches")],
            [InlineKeyboardButton(text="💳 Тарифы и подписка", callback_data="btn_tariffs"),
             InlineKeyboardButton(text="🎟 Промокод", callback_data="btn_promo")],
            [InlineKeyboardButton(text="👤 Профиль", callback_data="btn_profile"),
             InlineKeyboardButton(text="🚫 Чёрный список", callback_data="btn_blacklist")],
            [InlineKeyboardButton(text="❓ Как это работает", callback_data="btn_about")],
        ]
    )


def get_bottom_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🏠 Главное меню")]],
        resize_keyboard=True,
        is_persistent=True,
    )


async def _send_main_menu(message: Message, storage: BotStorage, include_greeting: bool = False) -> None:
    user_id = message.from_user.id
    storage.register_user(user_id, message.from_user.username, message.from_user.first_name)
    tasks = storage.get_user_tasks(user_id)
    active = sum(1 for t in tasks if t.get("is_active", True))
    plan = storage.get_user_plan(user_id)
    if include_greeting:
        await message.answer(
            f"{greeting(message.from_user.first_name, datetime.now(MOSCOW_TIME).hour)}",
            reply_markup=get_bottom_menu_keyboard(),
        )
    text = (
        "<b>YarScout — радар выгодных объявлений Avito</b>\n"
        "Нажмите «Новый радар», укажите товар и бюджет — свежие лоты ниже рынка будут приходить прямо сюда.\n\n"
        f"Тариф <b>{plan['label']}</b> · Активные радары <b>{active}/{plan['max_radars']}</b>"
    )
    await message.answer(text, reply_markup=get_main_menu_keyboard(), parse_mode="HTML")


@router.message(CommandStart())
async def cmd_start(message: Message, storage: BotStorage, command: CommandObject, state: FSMContext | None = None):
    if state is not None:
        await state.clear()
    if command.args == "notifytest":
        await notify_test(message)
        return
    if command.args == "register":
        await cb_web_login(message, storage)
        return
    user_id = message.from_user.id
    storage.register_user(user_id, message.from_user.username, message.from_user.first_name)
    if command.args in ("buy_pro", "buy_team"):
        plan_key = command.args.split("_", 1)[1]
        await show_plan_checkout(message, storage, plan_key)
        return
    await _send_main_menu(message, storage, include_greeting=True)


@router.message(F.text == "🏠 Главное меню")
@router.message(Command("menu"))
async def msg_main_menu(message: Message, storage: BotStorage, state: FSMContext | None = None):
    if state is not None:
        await state.clear()
    await _send_main_menu(message, storage, include_greeting=False)


@router.callback_query(F.data == "btn_main_menu")
async def cb_main_menu(call: CallbackQuery, storage: BotStorage):
    await call.answer()
    tasks = storage.get_user_tasks(call.from_user.id)
    active = sum(1 for t in tasks if t.get("is_active", True))
    plan = storage.get_user_plan(call.from_user.id)
    text = (
        "<b>YarScout</b>\n\n"
        f"Тариф <b>{plan['label']}</b> · Активные радары <b>{active}/{plan['max_radars']}</b>"
    )
    await call.message.edit_text(text, reply_markup=get_main_menu_keyboard(), parse_mode="HTML")


@router.callback_query(F.data == "btn_profile")
@router.message(Command("profile"))
async def cb_profile(event: Message | CallbackQuery, storage: BotStorage):
    user_id = event.from_user.id
    username = event.from_user.username
    storage.register_user(user_id, username, event.from_user.first_name)
    info = storage.get_user_info(user_id)
    tasks = storage.get_user_tasks(user_id)
    active = sum(1 for t in tasks if t.get("is_active", True))
    plan = info["plan"]

    devices = storage.list_user_devices(user_id)
    uname = f"@{escape(info['username'])}" if info.get("username") else "не указан"
    text = (
        "👤 <b>Профиль оператора</b>\n\n"
        f"• <b>Telegram:</b> {uname} (<code>{user_id}</code>)\n"
        f"{account_dates(info)}\n"
        f"• <b>Тариф:</b> {plan['label']} (до {plan['max_radars']} радаров)\n"
        f"• <b>Устройства:</b> {len(devices)} / {MAX_DEVICES_PER_USER} подключено\n"
        f"• <b>Баланс:</b> <b>{info['balance']} ₽</b>\n"
        f"• <b>Радары:</b> {active} активных / {len(tasks)} всего\n\n"
        "<i>Все изменения на сайте и в боте синхронизируются мгновенно.</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Сменить тариф", callback_data="btn_tariffs"),
         InlineKeyboardButton(text="🎟 Ввести промокод", callback_data="btn_promo")],
        [InlineKeyboardButton(text=f"📱 Устройства ({len(devices)}/{MAX_DEVICES_PER_USER})", callback_data="btn_devices"),
         InlineKeyboardButton(text="🔑 Код для сайта", callback_data="btn_web_login")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="btn_main_menu")],
    ])
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "btn_devices")
@router.message(Command("devices"))
async def cb_devices(event: Message | CallbackQuery, storage: BotStorage):
    user_id = event.from_user.id
    storage.register_user(user_id, event.from_user.username, event.from_user.first_name)
    devices = storage.list_user_devices(user_id)
    buttons = []
    if not devices:
        text = (
            f"📱 <b>Подключённые устройства (0/{MAX_DEVICES_PER_USER})</b>\n\n"
            "Сейчас нет активных веб-сессий.\n"
            f"К одному аккаунту можно подключить до <b>{MAX_DEVICES_PER_USER} устройств</b> одновременно."
        )
    else:
        lines = [
            f"📱 <b>Подключённые устройства ({len(devices)}/{MAX_DEVICES_PER_USER})</b>\n",
            f"Лимит: <b>{MAX_DEVICES_PER_USER} устройств</b> на одну подписку.\n",
        ]
        for idx, dev in enumerate(devices, 1):
            dt = datetime.fromtimestamp(dev["created_at"], MOSCOW_TIME).strftime("%d.%m %H:%M") if dev.get("created_at") else "—"
            name = escape(dev.get("device_name") or "Веб-устройство")
            lines.append(f"{idx}. <b>{name}</b> · вход {dt} МСК")
            if dev.get("device_id"):
                buttons.append([
                    InlineKeyboardButton(
                        text=f"❌ Отключить: {dev.get('device_name', 'Устройство')[:22]}",
                        callback_data=f"revoke_device:{dev['device_id']}",
                    )
                ])
        text = "\n".join(lines)
        buttons.append([InlineKeyboardButton(text="🗑 Отключить все устройства", callback_data="revoke_all_devices")])

    buttons.append([InlineKeyboardButton(text="👤 Профиль", callback_data="btn_profile"),
                    InlineKeyboardButton(text="🏠 Главное меню", callback_data="btn_main_menu")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data.regexp(r"^revoke_device:[a-f0-9]{4,16}$"))
async def cb_revoke_device(call: CallbackQuery, storage: BotStorage):
    device_id = call.data.split(":", 1)[1]
    if storage.revoke_device(call.from_user.id, device_id):
        await call.answer("Устройство отключено")
    else:
        await call.answer("Сессия уже завершена", show_alert=True)
    await cb_devices(call, storage)


@router.callback_query(F.data == "revoke_all_devices")
async def cb_revoke_all_devices(call: CallbackQuery, storage: BotStorage):
    count = storage.revoke_all_devices(call.from_user.id)
    await call.answer(f"Отключено устройств: {count}")
    await cb_devices(call, storage)


async def show_plan_checkout(event: Message | CallbackQuery, storage: BotStorage, plan_key: str):
    if plan_key not in ("pro", "team"):
        return
    user_id = event.from_user.id
    info = storage.get_user_info(user_id)
    plan = PLANS[plan_key]
    current_plan = info["plan"]
    balance = int(info.get("balance", 0))
    enough = balance >= plan["price"]

    text = (
        f"💳 <b>Оформление тарифа {plan['label']}</b>\n\n"
        f"• <b>Стоимость:</b> {plan['price']} ₽ / мес\n"
        f"• <b>Лимит радаров:</b> до {plan['max_radars']}\n"
        f"• <b>Скорость опроса:</b> каждые {plan['speed_sec']} сек\n"
        f"• <b>Инфраструктура:</b> сервер и RU-прокси уже включены\n\n"
        f"Ваш текущий тариф: <b>{current_plan['label']}</b> · Баланс: <b>{balance} ₽</b>\n\n"
        + (
            "На вашем балансе достаточно средств — нажмите кнопку ниже для мгновенной активации."
            if enough
            else "Для активации пополните баланс через администратора или введите промокод, выданный после оплаты."
        )
    )
    buttons = []
    if enough:
        buttons.append([
            InlineKeyboardButton(
                text=f"⚡ Активировать за {plan['price']} ₽",
                callback_data=f"buy_plan_balance:{plan_key}",
            )
        ])
    buttons.append([InlineKeyboardButton(text="🎟 Активировать промокод", callback_data="btn_promo")])
    buttons.append([InlineKeyboardButton(text="⬅️ Все тарифы", callback_data="btn_tariffs")])
    buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="btn_main_menu")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "btn_tariffs")
@router.message(Command("tariffs"))
async def cb_tariffs(event: Message | CallbackQuery, storage: BotStorage):
    user_id = event.from_user.id
    storage.register_user(user_id, event.from_user.username, event.from_user.first_name)
    info = storage.get_user_info(user_id)
    current = info["plan"]

    text = (
        "💳 <b>Тарифы YarScout</b>\n\n"
        "• <b>Пробный (48 часов)</b> — 0 ₽\n"
        "  2 радара · опрос каждые 15 сек · фильтр минус-слов\n\n"
        "• <b>Pro</b> — <b>1 490 ₽ / мес</b>\n"
        "  15 радаров · опрос каждые 5 сек · отсечение магазинов, VAS и чёрный список\n\n"
        "• <b>Team</b> — <b>3 490 ₽ / мес</b>\n"
        "  50 радаров · опрос каждые 3 сек · мульти-городской поиск и приоритетные RU-прокси\n\n"
        f"Ваш текущий тариф: <b>{current['label']}</b> · Баланс: <b>{info['balance']} ₽</b>\n"
        "<i>Серверы и пул RU-прокси уже включены в стоимость тарифа.</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚡ Выбрать Pro — 1 490 ₽", callback_data="select_plan:pro")],
        [InlineKeyboardButton(text="🚀 Выбрать Team — 3 490 ₽", callback_data="select_plan:team")],
        [InlineKeyboardButton(text="🎟 Активировать промокод", callback_data="btn_promo")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="btn_main_menu")],
    ])
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data.in_({"select_plan:pro", "select_plan:team"}))
async def cb_select_plan(call: CallbackQuery, storage: BotStorage):
    plan_key = call.data.split(":", 1)[1]
    await show_plan_checkout(call, storage, plan_key)


@router.callback_query(F.data.in_({"buy_plan_balance:pro", "buy_plan_balance:team"}))
async def cb_buy_plan_balance(call: CallbackQuery, storage: BotStorage):
    plan_key = call.data.split(":", 1)[1]
    result = storage.purchase_plan_from_balance(call.from_user.id, plan_key)
    if not result["ok"]:
        await call.answer(result["error"], show_alert=True)
        return
    plan = result["plan"]
    text = (
        f"🎉 <b>Тариф {plan['label']} активирован!</b>\n\n"
        f"• Доступно радаров: <b>{plan['max_radars']}</b>\n"
        f"• Скорость опроса: <b>{plan['speed_sec']} сек</b>\n"
        f"• Остаток баланса: <b>{result['balance']} ₽</b>\n\n"
        "Можете сразу запускать новые поиски!"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Новый радар", callback_data="btn_add_search"),
         InlineKeyboardButton(text="📋 Мои радары", callback_data="btn_my_searches")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="btn_main_menu")],
    ])
    await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await call.answer("Подписка активирована!")


@router.callback_query(F.data == "btn_promo")
@router.message(Command("promo"))
async def cb_promo(event: Message | CallbackQuery, state: FSMContext, storage: BotStorage):
    storage.register_user(event.from_user.id, event.from_user.username, event.from_user.first_name)
    if isinstance(event, Message) and event.text:
        parts = event.text.strip().split(maxsplit=1)
        if len(parts) == 2:
            res = storage.redeem_promo(event.from_user.id, parts[1])
            msg = f"✅ {res['message']}!" if res["ok"] else f"⚠️ {res['error']}"
            await event.answer(msg, reply_markup=get_main_menu_keyboard())
            return

    await state.set_state(PromoStates.waiting_for_code)
    text = (
        "🎟 <b>Активация промокода</b>\n\n"
        "Отправьте промокод ответным сообщением (например, <code>YAR-PRO30</code>).\n"
        "После активации тариф или баланс начислятся мгновенно."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="btn_cancel_fsm")]
    ])
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML")


@router.message(PromoStates.waiting_for_code)
async def process_promo_code(message: Message, state: FSMContext, storage: BotStorage):
    raw_code = (message.text or "").strip().upper()
    await state.clear()
    if not raw_code or len(raw_code) > 24:
        await message.answer("⚠️ Некорректный формат промокода.", reply_markup=get_main_menu_keyboard())
        return
    res = storage.redeem_promo(message.from_user.id, raw_code)
    if res["ok"]:
        await message.answer(
            f"🎉 <b>Промокод активирован!</b>\n\n{escape(res['message'])}.",
            reply_markup=get_main_menu_keyboard(),
            parse_mode="HTML",
        )
    else:
        await message.answer(
            f"⚠️ {escape(res['error'])}.",
            reply_markup=get_main_menu_keyboard(),
            parse_mode="HTML",
        )


@router.callback_query(F.data == "btn_web_login")
@router.message(Command("web"))
async def cb_web_login(event: Message | CallbackQuery, storage: BotStorage):
    user_id = event.from_user.id
    username = event.from_user.username
    chat = event.chat if isinstance(event, Message) else event.message.chat
    if chat.type != "private":
        await event.answer("Для получения личного кода откройте личный чат с ботом.")
        return
    code = storage.create_auth_code(user_id, username, event.from_user.first_name)
    info = storage.get_user_info(user_id)
    text = (
        f"{greeting(event.from_user.first_name, datetime.now(MOSCOW_TIME).hour)}\n\n"
        f"{account_dates(info)}\n\n"
        f"Ваш код для входа на сайт YarScout · <code>{code}</code>\n"
        "Вернитесь на сайт и введите эти шесть цифр. Код действует 10 минут."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Открыть YarScout в Telegram", web_app=WebAppInfo(url=WEB_APP_URL))],
        [InlineKeyboardButton(text="🔄 Обновить код", callback_data="btn_web_login")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="btn_main_menu")],
    ])
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML")


@router.message(Command("notifytest"))
async def notify_test(message: Message):
    if message.chat.type == "private":
        await message.answer(
            "Проверка YarScout: Telegram доставил тестовое сообщение. "
            "Работу поиска Avito можно проверить отдельно кнопкой «Проверить» рядом с радаром."
        )


@router.callback_query(F.data == "btn_about")
async def cb_about(call: CallbackQuery):
    text = (
        "❓ <b>Как работает YarScout</b>\n\n"
        "1️⃣ <b>Создайте радар</b> — на сайте через удобный конструктор или прямо здесь по ссылке Avito.\n"
        "2️⃣ <b>Настройте фильтры</b> — исключите магазины, перекупов и минус-слова вроде «ремонт» или «копия».\n"
        "3️⃣ <b>Получайте лоты первым</b> — бот проверяет выдачу в фоне и сразу шлёт карточку с ценой, фото и кнопкой перехода.\n\n"
        "💡 <i>Совет: под любым пришедшим объявлением можно в 1 клик забанить продавца или поставить радар на паузу.</i>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить первый поиск", callback_data="btn_add_search")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="btn_main_menu")]
        ]
    )
    await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await call.answer()


# ==================== МОИ ПОИСКИ ====================

@router.callback_query(F.data == "btn_my_searches")
@router.message(Command("my_searches"))
async def show_my_searches(event: Message | CallbackQuery, storage: BotStorage):
    user_id = event.from_user.id
    tasks = storage.get_user_tasks(user_id)

    if not tasks:
        text = "📭 У вас пока нет активных поисков.\nНажмите <b>«Добавить поиск»</b>, чтобы запустить мониторинг!"
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="➕ Добавить поиск", callback_data="btn_add_search")],
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="btn_main_menu")]
            ]
        )
        if isinstance(event, CallbackQuery):
            await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
            await event.answer()
        else:
            await event.answer(text, reply_markup=kb, parse_mode="HTML")
        return

    text = f"📋 <b>Ваши поиски ({len(tasks)}):</b>\n\n"
    keyboard_buttons = []

    for t in tasks:
        status_emoji = "🟢" if t.get("is_active", True) else "⏸"
        status_text = "Активен" if t.get("is_active", True) else "На паузе"
        text += f"{status_emoji} <b>{escape(t.get('name', 'Без названия'))}</b> (#{t['id']})\n"
        text += f"   Статус: {status_text}\n"
        if t.get("is_active"):
            note = {
                "source_limited": "Avito временно ограничил запросы",
                "source_error": "Не удалось получить выдачу Avito",
                "telegram_error": "Ошибка доставки в Telegram · находка сохранена в ленте",
                "ok": "Поисковая выдача получена",
            }.get(t.get("scan_status"), "Ожидается первая проверка")
            text += f"   Проверка: {note}\n"
        text += f"   Магазины: {'Исключены' if t.get('filter_shops') else 'Включены'}\n"
        if t.get("filter_words"):
            text += f"   Минус-слова: {escape(', '.join(t['filter_words']))}\n"
        text += "\n"

        # Кнопки управления для каждой задачи
        toggle_btn = InlineKeyboardButton(
            text="⏸ Пауза" if t.get("is_active", True) else "▶️ Запустить",
            callback_data=f"toggle_task:{t['id']}"
        )
        del_btn = InlineKeyboardButton(text="🗑 Удалить", callback_data=f"delete_task:{t['id']}")
        keyboard_buttons.append([toggle_btn, del_btn])

    keyboard_buttons.append([InlineKeyboardButton(text="➕ Добавить еще", callback_data="btn_add_search")])
    keyboard_buttons.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="btn_main_menu")])

    kb = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data.regexp(r"^toggle_task:[1-9][0-9]{0,15}$"))
async def cb_toggle_task(call: CallbackQuery, storage: BotStorage):
    task_id = int(call.data.split(":")[1])
    task = storage.get_task(task_id, owner_id=call.from_user.id)
    if task:
        new_status = not task.get("is_active", True)
        try:
            storage.set_task_status(task_id, new_status, owner_id=call.from_user.id)
        except RadarLimitReached as exc:
            await call.answer(str(exc), show_alert=True)
            return
        await call.answer(f"Поиск #{task_id}: {'запущен' if new_status else 'поставлен на паузу'}")
        await show_my_searches(call, storage)
    else:
        await call.answer("Поиск не найден", show_alert=True)


@router.callback_query(F.data.regexp(r"^delete_task:[1-9][0-9]{0,15}$"))
async def cb_delete_task(call: CallbackQuery, storage: BotStorage):
    task_id = int(call.data.split(":")[1])
    if not storage.delete_task(task_id, owner_id=call.from_user.id):
        await call.answer("Поиск не найден", show_alert=True)
        return
    await call.answer(f"Поиск #{task_id} удален!")
    await show_my_searches(call, storage)


@router.callback_query(F.data.regexp(r"^pause_task:[1-9][0-9]{0,15}$"))
async def cb_pause_task(call: CallbackQuery, storage: BotStorage):
    task_id = int(call.data.split(":")[1])
    task = storage.get_task(task_id, owner_id=call.from_user.id)
    if task:
        storage.set_task_status(task_id, False, owner_id=call.from_user.id)
        await call.answer(f"⏸ Радар «{task.get('name', task_id)}» поставлен на паузу", show_alert=True)
    else:
        await call.answer("Радар не найден", show_alert=True)


# ==================== ЧЕРНЫЙ СПИСОК ПРОДАВЦОВ ====================

@router.callback_query(F.data.startswith("block_seller:"))
async def cb_block_seller(call: CallbackQuery, storage: BotStorage):
    seller_id = call.data.split(":")[1]
    storage.block_seller(call.from_user.id, seller_id)
    await call.answer(f"🚫 Продавец (ID: {seller_id}) добавлен в ваш черный список!", show_alert=True)


@router.callback_query(F.data == "btn_blacklist")
async def cb_blacklist(call: CallbackQuery, storage: BotStorage):
    blocked = storage.get_blocked_sellers(call.from_user.id)
    buttons = []
    if not blocked:
        text = "🚫 <b>Черный список пуст.</b>\nВы можете банить продавцов кнопкой под любым пришедшим объявлением."
    else:
        text = f"🚫 <b>Черный список продавцов ({len(blocked)}):</b>\nНажмите на продавца, чтобы разблокировать:"
        for s in blocked[:10]:
            buttons.append([InlineKeyboardButton(text=f"✅ Разблокировать {s}", callback_data=f"unblock_seller:{s}")])
        buttons.append([InlineKeyboardButton(text="🗑 Очистить весь список", callback_data="clear_blacklist")])

    buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="btn_main_menu")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("unblock_seller:"))
async def cb_unblock_seller(call: CallbackQuery, storage: BotStorage):
    seller_id = call.data.split(":", 1)[1]
    storage.unblock_seller(call.from_user.id, seller_id)
    await call.answer(f"✅ Продавец {seller_id} разблокирован")
    await cb_blacklist(call, storage)


@router.callback_query(F.data == "clear_blacklist")
async def cb_clear_blacklist(call: CallbackQuery, storage: BotStorage):
    storage.clear_blacklist(call.from_user.id)
    await call.answer("🗑 Черный список очищен")
    await cb_blacklist(call, storage)


# ==================== ДОБАВЛЕНИЕ ПОИСКА (FSM) ====================

@router.callback_query(F.data == "btn_add_search")
async def start_add_search(call: CallbackQuery, state: FSMContext, storage: BotStorage):
    if not storage.can_add_radar(call.from_user.id):
        plan = storage.get_user_plan(call.from_user.id)
        if plan["status"] == "expired":
            await call.answer(str(TrialExpired()), show_alert=True)
            return
        await call.answer(
            f"Достигнут лимит ({plan['max_radars']}) для тарифа {plan['label']}. Удалите старый радар или обновите тариф.",
            show_alert=True
        )
        return
    await state.set_state(AddSearchStates.waiting_for_url)
    text = (
        "<b>Что ищем?</b>\n\n"
        "Отправьте название товара, например <code>iPhone 15 Pro</code>. "
        "Можно также отправить готовую ссылку поиска с Avito."
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="btn_cancel_fsm")]]
    )
    await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "btn_cancel_fsm")
async def cancel_fsm(call: CallbackQuery, state: FSMContext, storage: BotStorage):
    await state.clear()
    await cb_main_menu(call, storage)


@router.message(AddSearchStates.waiting_for_url)
async def process_url(message: Message, state: FSMContext):
    user_input = (message.text or "").strip()
    if not user_input:
        await message.answer("Отправьте поисковый запрос или HTTPS-ссылку на Avito.")
        return
    if valid_avito_url(user_input):
        await state.update_data(url=user_input)
        await state.set_state(AddSearchStates.waiting_for_name)
        await message.answer(
            "✏️ <b>Шаг 2 из 4: Назовите этот поиск</b>\n\n"
            "Это имя будет отображаться в уведомлениях.\n"
            "<i>Например: iPhone 15 Pro Казань</i>"
        )
    else:
        # Пользователь ввел модель или поисковый запрос текстом
        if "://" in user_input or len(user_input) > 100:
            await message.answer("Введите запрос до 100 символов или HTTPS-ссылку на Avito.")
            return
        encoded = urllib.parse.quote_plus(user_input)
        url = f"https://www.avito.ru/rossiya?q={encoded}&s=104"
        await state.update_data(url=url, name=user_input)
        await state.set_state(AddSearchStates.waiting_for_words)
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="⏩ Пропустить минус-слова", callback_data="skip_words")]]
        )
        await message.answer(
            f"✅ <b>Запрос принят:</b> <code>{escape(user_input)}</code>\n"
            "Поиск будет идти по всей России.\n\n"
            "🚫 <b>Шаг 2 из 3: Введите минус-слова (через запятую)</b>\n"
            "<i>Например: копия, разбит, запчасти</i>\n\n"
            "Или нажмите кнопку «Пропустить»:",
            reply_markup=kb,
            parse_mode="HTML"
        )


@router.message(AddSearchStates.waiting_for_name)
async def process_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if not 1 <= len(name) <= 100:
        await message.answer("Введите имя от 1 до 100 символов.")
        return
    await state.update_data(name=name)
    await state.set_state(AddSearchStates.waiting_for_words)

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⏩ Пропустить минус-слова", callback_data="skip_words")]]
    )
    await message.answer(
        "🚫 <b>Шаг 3 из 4: Введите минус-слова (через запятую)</b>\n\n"
        "Объявления с этими словами в названии будут автоматически отбрасываться.\n"
        "<i>Например: копия, реплика, разбит, запчасти</i>\n\n"
        "Или нажмите кнопку «Пропустить»:",
        reply_markup=kb,
        parse_mode="HTML"
    )


@router.callback_query(AddSearchStates.waiting_for_words, F.data == "skip_words")
async def skip_words_callback(call: CallbackQuery, state: FSMContext):
    await state.update_data(filter_words=[])
    await ask_shops_step(call.message, state, is_edit=True)
    await call.answer()


@router.message(AddSearchStates.waiting_for_words)
async def process_words(message: Message, state: FSMContext):
    raw = message.text or ""
    words = [w.strip() for w in raw.split(",") if w.strip()]
    if len(words) > 30 or any(len(word) > 100 for word in words):
        await message.answer("Допускается до 30 слов длиной до 100 символов.")
        return
    await state.update_data(filter_words=words)
    await ask_shops_step(message, state, is_edit=False)


async def ask_shops_step(message: Message, state: FSMContext, is_edit: bool = False):
    await state.set_state(AddSearchStates.waiting_for_shops)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👤 Только частные лица", callback_data="shops_exclude"),
                InlineKeyboardButton(text="🏬 Все (включая магазины)", callback_data="shops_include")
            ]
        ]
    )
    text = "🏪 <b>Шаг 4 из 4: Отсекать коммерческие магазины?</b>\n\nПерекупщики обычно отслеживают только частников."
    if is_edit:
        await message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(AddSearchStates.waiting_for_shops, F.data.in_({"shops_include", "shops_exclude"}))
async def finish_add_search(call: CallbackQuery, state: FSMContext, storage: BotStorage):
    filter_shops = (call.data == "shops_exclude")
    data = await state.get_data()
    await state.clear()

    user_id = call.from_user.id
    chat_id = call.message.chat.id

    try:
        task_id = storage.add_task(
            user_id=user_id,
            chat_id=chat_id,
            name=data.get("name", "Поиск"),
            url=data["url"],
            filter_shops=filter_shops,
            filter_words=data.get("filter_words", []),
            filter_mode="exclude",
            ignore_vas=True
        )
    except RadarLimitReached as exc:
        await call.message.edit_text(str(exc), reply_markup=get_main_menu_keyboard())
        await call.answer(str(exc), show_alert=True)
        return

    text = (
        f"🎉 <b>Поиск успешно сохранен и запущен!</b>\n\n"
        f"📌 <b>Название:</b> {escape(data.get('name', ''))}\n"
        f"🏪 <b>Магазины:</b> {'Отсекаются (только частники)' if filter_shops else 'Включены'}\n"
        f"🚫 <b>Минус-слова:</b> {escape(', '.join(data.get('filter_words', []))) or 'Нет'}\n\n"
        f"⚡ <i>Как только на Авито появится свежий лот, вы мгновенно получите карточку с фото и кнопками прямо сюда!</i>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📋 Мои поиски", callback_data="btn_my_searches")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="btn_main_menu")]
        ]
    )
    await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await call.answer()
