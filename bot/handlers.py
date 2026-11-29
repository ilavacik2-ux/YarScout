from __future__ import annotations
import re
from typing import Union
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from .storage import BotStorage
from .config import WEB_APP_URL

router = Router()


class AddSearchStates(StatesGroup):
    waiting_for_url = State()
    waiting_for_name = State()
    waiting_for_words = State()
    waiting_for_shops = State()


def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⚡️ Открыть YarScout (Mini App)",
                    web_app=WebAppInfo(url=WEB_APP_URL)
                )
            ],
            [
                InlineKeyboardButton(
                    text="🎨 Сравнить логотипы (Nexcube & Gustavo)",
                    web_app=WebAppInfo(url=f"{WEB_APP_URL}/logo-preview.html")
                )
            ],
            [
                InlineKeyboardButton(text="➕ Добавить поиск в чате", callback_data="btn_add_search"),
                InlineKeyboardButton(text="📋 Мои поиски", callback_data="btn_my_searches")
            ],
            [
                InlineKeyboardButton(text="🚫 Черный список", callback_data="btn_blacklist"),
                InlineKeyboardButton(text="ℹ️ О сервисе", callback_data="btn_about")
            ]
        ]
    )


@router.message(CommandStart())
async def cmd_start(message: Message, storage: BotStorage):
    user_id = message.from_user.id
    username = message.from_user.username
    storage.register_user(user_id, username)

    text = (
        "🦅 <b>Добро пожаловать в «YarScout»!</b>\n\n"
        "Умный сервис мониторинга и мгновенного перехвата новых объявлений с <b>Avito</b>.\n"
        "Мы отслеживаем появление выгодных лотов быстрее остальных покупателей и перекупов.\n\n"
        "🔹 <b>Как начать?</b>\n"
        "Нажмите кнопку <b>«➕ Добавить поиск в чате»</b> ниже, отправьте ссылку с Авито — и скаут сразу приступит к работе!"
    )
    await message.answer(text, reply_markup=get_main_menu_keyboard(), parse_mode="HTML")


@router.callback_query(F.data == "btn_main_menu")
async def cb_main_menu(call: CallbackQuery):
    text = "🦅 <b>Главное меню «YarScout»</b>\nВыберите действие:"
    await call.message.edit_text(text, reply_markup=get_main_menu_keyboard(), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "btn_about")
async def cb_about(call: CallbackQuery):
    text = (
        "ℹ️ <b>О сервисе «YarScout»:</b>\n\n"
        "• <b>Скорость:</b> опрос выдачи каждые 3–10 секунд.\n"
        "• <b>Фильтры:</b> отсечение минус-слов, коммерческих магазинов и поднятых (VAS) объявлений.\n"
        "• <b>Черный список:</b> блокируйте спам-продавцов в 1 клик прямо под объявлением.\n"
        "• <b>Поддержка команд:</b> добавляйте бота в свои закрытые группы перекупщиков."
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="btn_main_menu")]]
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
        text += f"{status_emoji} <b>{t.get('name', 'Без названия')}</b> (#{t['id']})\n"
        text += f"   Статус: {status_text}\n"
        text += f"   Магазины: {'Исключены' if t.get('filter_shops') else 'Включены'}\n"
        if t.get("filter_words"):
            text += f"   Минус-слова: {', '.join(t['filter_words'])}\n"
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


@router.callback_query(F.data.startswith("toggle_task:"))
async def cb_toggle_task(call: CallbackQuery, storage: BotStorage):
    task_id = int(call.data.split(":")[1])
    task = storage.get_task(task_id)
    if task:
        new_status = not task.get("is_active", True)
        storage.set_task_status(task_id, new_status)
        await call.answer(f"Поиск #{task_id}: {'запущен' if new_status else 'поставлен на паузу'}")
        await show_my_searches(call, storage)
    else:
        await call.answer("Поиск не найден", show_alert=True)


@router.callback_query(F.data.startswith("delete_task:"))
async def cb_delete_task(call: CallbackQuery, storage: BotStorage):
    task_id = int(call.data.split(":")[1])
    storage.delete_task(task_id)
    await call.answer(f"Поиск #{task_id} удален!")
    await show_my_searches(call, storage)


# ==================== ЧЕРНЫЙ СПИСОК ПРОДАВЦОВ ====================

@router.callback_query(F.data.startswith("block_seller:"))
async def cb_block_seller(call: CallbackQuery, storage: BotStorage):
    seller_id = call.data.split(":")[1]
    storage.block_seller(call.from_user.id, seller_id)
    await call.answer(f"🚫 Продавец (ID: {seller_id}) добавлен в ваш черный список!", show_alert=True)


@router.callback_query(F.data == "btn_blacklist")
async def cb_blacklist(call: CallbackQuery, storage: BotStorage):
    blocked = storage.get_blocked_sellers(call.from_user.id)
    if not blocked:
        text = "🚫 <b>Черный список пуст.</b>\nВы можете банить продавцов кнопкой под любым пришедшим объявлением."
    else:
        text = f"🚫 <b>Черный список продавцов ({len(blocked)}):</b>\n\n"
        for s in blocked:
            text += f"• ID продавца: <code>{s}</code>\n"

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="btn_main_menu")]]
    )
    await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await call.answer()


# ==================== ДОБАВЛЕНИЕ ПОИСКА (FSM) ====================

@router.callback_query(F.data == "btn_add_search")
async def start_add_search(call: CallbackQuery, state: FSMContext):
    await state.set_state(AddSearchStates.waiting_for_url)
    text = (
        "⚡️ <b>Шаг 1: Что будем отслеживать?</b>\n\n"
        "Отправьте в чат:\n"
        "• <b>Название / модель</b> (например: <code>iPhone 15 Pro</code> или <code>RTX 4070</code>) — бот сформирует радар сам!\n"
        "• <b>Или ссылку с Авито</b>, если хотите использовать готовый поиск с сайта."
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="btn_cancel_fsm")]]
    )
    await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "btn_cancel_fsm")
async def cancel_fsm(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb_main_menu(call)


@router.message(AddSearchStates.waiting_for_url)
async def process_url(message: Message, state: FSMContext):
    user_input = message.text.strip()
    if "avito.ru" in user_input:
        await state.update_data(url=user_input)
        await state.set_state(AddSearchStates.waiting_for_name)
        await message.answer(
            "✏️ <b>Шаг 2 из 4: Назовите этот поиск</b>\n\n"
            "Это имя будет отображаться в уведомлениях.\n"
            "<i>Например: iPhone 15 Pro Казань</i>"
        )
    else:
        # Пользователь ввел модель или поисковый запрос текстом
        encoded = urllib.parse.quote_plus(user_input)
        url = f"https://www.avito.ru/rossiya?q={encoded}&s=104"
        await state.update_data(url=url, name=user_input)
        await state.set_state(AddSearchStates.waiting_for_words)
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="⏩ Пропустить минус-слова", callback_data="skip_words")]]
        )
        await message.answer(
            f"✅ <b>Запрос принят:</b> <code>{user_input}</code>\n"
            "Радар автоматически настроен на мгновенный опрос свежих объявлений по России.\n\n"
            "🚫 <b>Шаг 2 из 3: Введите минус-слова (через запятую)</b>\n"
            "<i>Например: копия, разбит, запчасти</i>\n\n"
            "Или нажмите кнопку «Пропустить»:",
            reply_markup=kb,
            parse_mode="HTML"
        )


@router.message(AddSearchStates.waiting_for_name)
async def process_name(message: Message, state: FSMContext):
    name = message.text.strip()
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
    raw = message.text
    words = [w.strip() for w in raw.split(",") if w.strip()]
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


@router.callback_query(AddSearchStates.waiting_for_shops)
async def finish_add_search(call: CallbackQuery, state: FSMContext, storage: BotStorage):
    filter_shops = (call.data == "shops_exclude")
    data = await state.get_data()
    await state.clear()

    user_id = call.from_user.id
    chat_id = call.message.chat.id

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

    text = (
        f"🎉 <b>Поиск успешно сохранен и запущен!</b>\n\n"
        f"📌 <b>Название:</b> {data.get('name')}\n"
        f"🏪 <b>Магазины:</b> {'Отсекаются (только частники)' if filter_shops else 'Включены'}\n"
        f"🚫 <b>Минус-слова:</b> {', '.join(data.get('filter_words', [])) or 'Нет'}\n\n"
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
