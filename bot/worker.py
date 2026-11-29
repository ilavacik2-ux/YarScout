"""
Фоновый воркер мониторинга (BotWorker).
Периодически опрашивает Авито через RapiraBrain и рассылает карточки в Telegram.
"""
import asyncio
import logging
from typing import Optional
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from core import RapiraBrain, ProxyManager
from .storage import BotStorage

logger = logging.getLogger("BotWorker")


class BotWorker:
    def __init__(self, bot: Bot, storage: BotStorage, brain: Optional[RapiraBrain] = None):
        self.bot = bot
        self.storage = storage
        self.brain = brain or RapiraBrain()
        self.is_running = False

    def build_inline_keyboard(self, raw_buttons: list) -> InlineKeyboardMarkup:
        """Конвертирует сырые словари кнопок в InlineKeyboardMarkup aiogram."""
        inline_keyboard = []
        for row in raw_buttons:
            row_buttons = []
            for btn in row:
                if "url" in btn:
                    row_buttons.append(InlineKeyboardButton(text=btn["text"], url=btn["url"]))
                elif "callback_data" in btn:
                    row_buttons.append(InlineKeyboardButton(text=btn["text"], callback_data=btn["callback_data"]))
            if row_buttons:
                inline_keyboard.append(row_buttons)
        return InlineKeyboardMarkup(inline_keyboard=inline_keyboard)

    async def run_worker(self, interval: int = 8):
        self.is_running = True
        logger.info(f"Фоновый воркер мониторинга запущен (интервал: {interval} сек)")

        while self.is_running:
            try:
                tasks = self.storage.get_all_active_search_tasks()
                if tasks:
                    logger.debug(f"Проверка {len(tasks)} активных поисковых задач...")

                for task in tasks:
                    task_info = self.storage.get_task(task.id)
                    if not task_info or not task_info.get("is_active", True):
                        continue

                    chat_id = task_info.get("chat_id") or task_info.get("user_id")
                    if not chat_id:
                        continue

                    # Запускаем обработку через RapiraBrain
                    # Оборачиваем синхронный парсинг в отдельный поток, чтобы не блокировать asyncio loop
                    alerts = await asyncio.to_thread(self.brain.process_task, task)

                    for alert in alerts:
                        caption = alert["message_html"]
                        keyboard = self.build_inline_keyboard(alert["inline_keyboard"])
                        photo_url = alert.get("photo_url")

                        try:
                            if photo_url:
                                await self.bot.send_photo(
                                    chat_id=chat_id,
                                    photo=photo_url,
                                    caption=caption,
                                    reply_markup=keyboard,
                                    parse_mode="HTML"
                                )
                            else:
                                await self.bot.send_message(
                                    chat_id=chat_id,
                                    text=caption,
                                    reply_markup=keyboard,
                                    parse_mode="HTML"
                                )
                            logger.info(f"✅ Алерт #{alert['item_id']} успешно доставлен в чат {chat_id}")
                        except Exception as e:
                            logger.error(f"Ошибка отправки алерта #{alert['item_id']} в чат {chat_id}: {e}")

                        # Защита от лимитов Telegram API
                        await asyncio.sleep(0.1)

            except Exception as e:
                logger.error(f"Исключение в основном цикле воркера: {e}")

            await asyncio.sleep(interval)

    def stop(self):
        self.is_running = False
        logger.info("Фоновый воркер остановлен.")
