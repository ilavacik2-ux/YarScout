"""
Фоновый воркер мониторинга (BotWorker).
Периодически опрашивает Авито через RapiraBrain, рассылает карточки в Telegram
и отправляет автоматические сервисные уведомления о статусе подписки.
"""
import asyncio
import logging
import time
from typing import Optional
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup

from core import AvitoBlockException, RapiraBrain
from .cards import render_status_card
from .storage import BotStorage

logger = logging.getLogger("BotWorker")


class BotWorker:
    def __init__(self, bot: Bot, storage: BotStorage, brain: Optional[RapiraBrain] = None):
        self.bot = bot
        self.storage = storage
        self.brain = brain or RapiraBrain()
        self.is_running = False
        self._last_notice_check = 0.0
        self._seed_deduplicator()

    def _seed_deduplicator(self) -> None:
        """Восстанавливает уже отправленные объявления из хранилища, чтобы не слать дубли после рестарта."""
        try:
            for user in self.storage.get_all_users_summary():
                for alert in self.storage.get_user_alerts(user["user_id"], limit=30):
                    tid = alert.get("task_id")
                    iid = alert.get("item_id")
                    if tid is not None and iid:
                        self.brain.deduplicator.mark_seen(int(tid), str(iid))
        except Exception:
            logger.debug("Не удалось предзагрузить историю дедупликации")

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

    async def check_lifecycle_notifications(self) -> None:
        """Автоматически отправляет красивые карточки при 50% триала, за 3 часа и по истечении."""
        now = time.time()
        if now - self._last_notice_check < 60:
            return
        self._last_notice_check = now

        promo_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⚡ Подключить Pro — 1 490 ₽", callback_data="select_plan:pro")],
                [InlineKeyboardButton(text="🎟 Ввести промокод", callback_data="btn_promo"),
                 InlineKeyboardButton(text="🏠 Главное меню", callback_data="btn_main_menu")],
            ]
        )

        for user in self.storage.get_all_users_summary():
            uid = int(user["user_id"])
            if uid <= 0 or not user.get("is_active", True):
                continue
            plan = user.get("plan") or {}
            status = plan.get("status")
            ends_at = plan.get("trial_ends_at")

            if status == "trial" and ends_at:
                remaining = ends_at - now
                if 3 * 3600 < remaining <= 24 * 3600 and self.storage.claim_notice(uid, "trial_50"):
                    card = render_status_card(
                        title="ТРИАЛ\nНА ИСХОДЕ",
                        subtitle="24 ЧАСА ИЗ 48 ЧАСОВ",
                        metric="50%",
                        metric_caption="ОСТАЛОСЬ",
                        accent="amber",
                    )
                    caption = (
                        "⏳ <b>Осталось 50% пробного периода (24 часа)</b>\n\n"
                        "Ваши радары продолжают ловить выгодные лоты на Avito. "
                        "Чтобы мониторинг не остановился после завершения триала, выберите тариф Pro или Team."
                    )
                    await self._send_notice_photo(uid, card, "trial-50.png", caption, promo_kb)
                elif 0 < remaining <= 3 * 3600 and self.storage.claim_notice(uid, "trial_3h"):
                    card = render_status_card(
                        title="СКОРО\nЗАВЕРШЕНИЕ",
                        subtitle="ОСТАЛОСЬ МЕНЕЕ 3 ЧАСОВ",
                        metric="3Ч",
                        metric_caption="ДО ПАУЗЫ",
                        accent="amber",
                    )
                    caption = (
                        "⚡ <b>До завершения пробного доступа осталось меньше 3 часов</b>\n\n"
                        "Активируйте подписку заранее — все настроенные радары и фильтры сохранятся без перерыва."
                    )
                    await self._send_notice_photo(uid, card, "trial-3h.png", caption, promo_kb)
            elif status == "paid" and plan.get("plan_expires_at"):
                remaining = plan["plan_expires_at"] - now
                if 0 < remaining <= 3 * 86400 and self.storage.claim_notice(uid, "paid_3d"):
                    days_left = max(1, int((remaining + 86399) // 86400))
                    card = render_status_card(
                        title="ПРОДЛИТЕ\nПОДПИСКУ",
                        subtitle=f"ТАРИФ {str(plan.get('label', 'PRO')).upper()}",
                        metric=f"{days_left}Д",
                        metric_caption="ОСТАЛОСЬ",
                        accent="amber",
                    )
                    caption = (
                        f"⏳ <b>До окончания подписки осталось {days_left} дн.</b>\n\n"
                        "Продлите тариф заранее в личном кабинете или в боте, чтобы радары продолжали работу без паузы."
                    )
                    await self._send_notice_photo(uid, card, "paid-3d.png", caption, promo_kb)
            elif status == "expired" and user.get("radars_total", 0) > 0:
                if self.storage.claim_notice(uid, "trial_expired"):
                    card = render_status_card(
                        title="РАДАРЫ\nНА ПАУЗЕ",
                        subtitle="ПРОБНЫЙ ПЕРИОД ЗАВЕРШЕН",
                        metric="0%",
                        metric_caption="ОСТАЛОСЬ",
                        accent="amber",
                    )
                    caption = (
                        "⏸ <b>Пробный период завершён — радары поставлены на паузу</b>\n\n"
                        "Все ваши поиски и чёрный список сохранены. Выберите тариф Pro или Team, чтобы мгновенно возобновить перехват."
                    )
                    await self._send_notice_photo(uid, card, "trial-end.png", caption, promo_kb)

    async def _send_notice_photo(
        self,
        chat_id: int,
        png_bytes: bytes,
        filename: str,
        caption: str,
        reply_markup: InlineKeyboardMarkup,
    ) -> None:
        try:
            await self.bot.send_photo(
                chat_id=chat_id,
                photo=BufferedInputFile(png_bytes, filename=filename),
                caption=caption,
                reply_markup=reply_markup,
                parse_mode="HTML",
            )
        except Exception:
            logger.debug("Не удалось отправить сервисное уведомление пользователю %s", chat_id)

    async def run_worker(self, interval: int = 15, task_delay: float = 1.5):
        self.is_running = True
        logger.info(f"Фоновый воркер мониторинга запущен (интервал: {interval} сек, задержка между задачами: {task_delay} сек)")
        consecutive_errors = 0

        while self.is_running:
            try:
                await self.check_lifecycle_notifications()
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
                            "seller_id": alert.get("seller_id") or (item.seller.id if item and item.seller else ""),
                            "is_shop": alert.get("is_shop", bool(item and item.seller and item.seller.is_shop)),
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
