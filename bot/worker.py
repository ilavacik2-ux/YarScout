"""
Фоновый воркер мониторинга (BotWorker).
Периодически опрашивает Авито через RapiraBrain и рассылает карточки в Telegram.
"""
import asyncio
import logging
import time
from typing import Optional
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from core import RapiraBrain, AvitoBlockException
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

    async def run_worker(self, interval: int = 15, task_delay: float = 1.5):
        self.is_running = True
        logger.info(f"Фоновый воркер мониторинга запущен (интервал: {interval} сек, задержка между задачами: {task_delay} сек)")
        consecutive_errors = 0

        while self.is_running:
            try:
                source_limited = False
                tasks = self.storage.get_all_active_search_tasks()
                if tasks:
                    logger.debug(f"Проверка {len(tasks)} активных поисковых задач...")

                for idx, task in enumerate(tasks):
                    task_info = self.storage.get_task(task.id)
                    if not task_info or not task_info.get("is_active", True):
                        continue

                    chat_id = task_info.get("chat_id") or task_info.get("user_id")
                    if not chat_id:
                        continue

                    # Запускаем обработку через RapiraBrain
                    # Оборачиваем синхронный парсинг в отдельный поток, чтобы не блокировать asyncio loop
                    user_id = task_info["user_id"]
                    if source_limited:
                        self.storage.record_scan_result(user_id, task.id, "source_limited")
                        continue
                    try:
                        alerts = await asyncio.to_thread(self.brain.process_task, task)
                    except AvitoBlockException:
                        source_limited = True
                        self.storage.record_scan_result(user_id, task.id, "source_limited")
                        logger.warning("Avito ограничил запросы. Следующая попытка после паузы.")
                        continue
                    except Exception:
                        self.storage.record_scan_result(user_id, task.id, "source_error")
                        logger.warning("Ошибка получения выдачи для радара #%s", task.id)
                        continue
                    scan_status = "ok"

                    for alert in alerts:
                        item = alert.get("item")
                        recorded = self.storage.add_alert(task_info["user_id"], {
                            "item_id": alert["item_id"],
                            "task_id": task.id,
                            "task_name": task.name,
                            "title": alert["title"],
                            "price": alert["price"],
                            "price_formatted": item.price_formatted if item else f"{alert['price']} ₽",
                            "location": item.location if item else "",
                            "url": item.url if item else "",
                            "photo_url": alert.get("photo_url"),
                            "ts": time.time(),
                        }, require_active=True)
                        if not recorded:
                            break

                        caption = alert["message_html"]
                        keyboard = self.build_inline_keyboard(alert["inline_keyboard"])
                        photo_url = alert.get("photo_url")

                        try:
                            if photo_url:
                                try:
                                    await self.bot.send_photo(chat_id=chat_id, photo=photo_url,
                                                              caption=caption, reply_markup=keyboard, parse_mode="HTML")
                                    continue_sending_text = False
                                except TelegramBadRequest:
                                    continue_sending_text = True
                            else:
                                continue_sending_text = True
                            if continue_sending_text:
                                await self.bot.send_message(chat_id=chat_id, text=caption,
                                                            reply_markup=keyboard, parse_mode="HTML")
                            logger.info("Находка доставлена для радара #%s", task.id)
                        except Exception:
                            scan_status = "telegram_error"
                            logger.warning("Telegram не принял находку для радара #%s", task.id)

                        # Защита от лимитов Telegram API
                        await asyncio.sleep(0.1)

                    if scan_status == "ok" and task_info.get("scan_status") == "telegram_error" and not alerts:
                        scan_status = "telegram_error"
                    self.storage.record_scan_result(user_id, task.id, scan_status)

                    if idx < len(tasks) - 1 and task_delay > 0:
                        await asyncio.sleep(task_delay)

                consecutive_errors = 0
                sleep_for = max(interval, 120) if source_limited else interval

            except Exception as e:
                consecutive_errors += 1
                sleep_for = min(interval * (2 ** min(consecutive_errors, 3)), 120)
                logger.error(f"Исключение в основном цикле воркера (повтор через {sleep_for}с): {e}")

            await asyncio.sleep(sleep_for)

    def stop(self):
        self.is_running = False
        logger.info("Фоновый воркер остановлен.")
