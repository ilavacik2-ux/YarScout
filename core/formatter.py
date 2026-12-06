"""
Модуль форматирования карточек объявлений для Telegram (TelegramAlertFormatter).
Генерирует стильные HTML-сообщения и inline-кнопки в стиле Рапиры.
"""
from html import escape
from typing import Dict, Any, List
from .models import AdItem, SearchTask


class TelegramAlertFormatter:
    @staticmethod
    def format_message(item: AdItem, task: SearchTask) -> str:
        """Формирует HTML-текст для карточки Telegram."""
        seller_badge = "🏪 Магазин" if item.seller and item.seller.is_shop else "👤 Частное лицо"
        seller_name = item.seller.name if item.seller else "Не указан"
        rating_str = f" ⭐ {escape(str(item.seller.rating))}" if item.seller and item.seller.rating else ""

        location_parts = []
        if item.location:
            location_parts.append(item.location)
        if item.metro:
            location_parts.append(f"м. {item.metro}")
        location_str = ", ".join(location_parts) if location_parts else "Локация не указана"

        lines = [
            f"⚡ <b>Новое объявление!</b> [{escape(task.name)}]",
            "",
            f"📦 <b>{escape(item.title)}</b>",
            f"💰 <b>{escape(item.price_formatted)}</b>",
            "",
            f"📍 {escape(location_str)}",
            f"{seller_badge}: <b>{escape(seller_name)}</b>{rating_str}",
        ]

        if item.is_vas:
            lines.append("<i>(Поднято в выдаче)</i>")

        return "\n".join(lines)

    @staticmethod
    def format_keyboard(item: AdItem, task: SearchTask) -> List[List[Dict[str, str]]]:
        """
        Формирует список инлайн-кнопок в формате Telegram Bot API:
        - Открыть на Авито
        - В черный список продавца
        """
        buttons = [
            [
                {"text": "🔗 Открыть на Авито", "url": item.url}
            ]
        ]

        row2 = []
        if item.seller and item.seller.id:
            row2.append({
                "text": "🚫 Забанить продавца",
                "callback_data": f"block_seller:{item.seller.id}"
            })

        row2.append({
            "text": "⏸ Пауза поиска",
            "callback_data": f"pause_task:{task.id}"
        })

        buttons.append(row2)
        return buttons
