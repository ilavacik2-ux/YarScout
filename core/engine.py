"""
Главный координатор (RapiraBrain / ScraperEngine).
Объединяет сбор данных, дедупликацию, фильтрацию и подготовку алертов.
"""
import logging
from typing import List, Dict, Any, Optional

from .models import AdItem, SearchTask
from .avito_parser import AvitoParser
from .filter_engine import FilterEngine
from .deduplicator import Deduplicator
from .formatter import TelegramAlertFormatter
from .proxy_manager import ProxyManager

logger = logging.getLogger("RapiraBrain")


class RapiraBrain:
    def __init__(
        self,
        proxy_manager: Optional[ProxyManager] = None,
        deduplicator: Optional[Deduplicator] = None
    ):
        self.proxy_manager = proxy_manager or ProxyManager()
        self.parser = AvitoParser(proxy_manager=self.proxy_manager)
        self.deduplicator = deduplicator or Deduplicator()

    def process_task(self, task: SearchTask) -> List[Dict[str, Any]]:
        """
        Выполняет один цикл мониторинга для задачи:
        1. Парсит страницу поисковой выдачи
        2. Отсеивает уже виденные объявления (Deduplicator)
        3. Пропускает через фильтры (минус-слова, магазины, бан-лист)
        4. Формирует готовые к отправке алерты
        """
        logger.info(f"Запуск проверки задачи #{task.id} [{task.name}]")

        try:
            raw_items = self.parser.parse_url(task.url)
        except Exception as e:
            logger.error(f"Ошибка при сборе данных для задачи #{task.id}: {e}")
            return []

        alerts: List[Dict[str, Any]] = []

        for item in raw_items:
            # 1. Проверка дедупликации
            if self.deduplicator.is_seen(task.id, item.id):
                continue

            # Помечаем, что объявление мы уже зарегистрировали
            self.deduplicator.mark_seen(task.id, item.id)

            # 2. Проверка фильтров
            matches, reject_reason = FilterEngine.matches_task(item, task)
            if not matches:
                logger.debug(f"Лот '{item.title}' (ID {item.id}) отсеян: {reject_reason}")
                continue

            # 3. Формирование алерта
            alert_payload = {
                "task_id": task.id,
                "item_id": item.id,
                "title": item.title,
                "price": item.price,
                "photo_url": item.main_image,
                "message_html": TelegramAlertFormatter.format_message(item, task),
                "inline_keyboard": TelegramAlertFormatter.format_keyboard(item, task),
                "item": item
            }
            alerts.append(alert_payload)
            logger.info(f"🔥 Найден новый лот для задачи #{task.id}: {item.title} ({item.price_formatted})")

        return alerts
