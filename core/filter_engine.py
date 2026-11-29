"""
Движок фильтрации (FilterEngine).
Реализует точную логику Рапиры:
- Минус-слова и плюс-слова
- Отсечение коммерческих магазинов и перекупщиков
- Черный список конкретных продавцов
- Отсечение поднятых объявлений (VAS / промо)
- Ценовые диапазоны
"""
import re
from typing import Tuple, Optional
from .models import AdItem, SearchTask


class FilterEngine:
    @staticmethod
    def _normalize(text: str) -> str:
        return text.lower().strip()

    @classmethod
    def matches_task(cls, item: AdItem, task: SearchTask) -> Tuple[bool, Optional[str]]:
        """
        Проверяет, подходит ли объявление под условия поисковой задачи.
        Возвращает (is_accepted, reject_reason).
        """
        # 1. Проверка черного списка продавцов
        if item.seller and item.seller.id in task.blocked_sellers:
            return False, f"Продавец в черном списке (ID: {item.seller.id})"

        # 2. Фильтр магазинов
        if task.filter_shops and item.seller and item.seller.is_shop:
            return False, "Отклонено фильтром: коммерческий магазин / компания"

        # 3. Фильтр поднятых объявлений (VAS)
        if task.ignore_vas and item.is_vas:
            return False, "Отклонено фильтром: поднятое/рекламное объявление (не новое)"

        # 4. Проверка цены
        if task.min_price is not None and item.price < task.min_price:
            return False, f"Цена {item.price} ниже минимума {task.min_price}"
        if task.max_price is not None and item.price > task.max_price:
            return False, f"Цена {item.price} выше максимума {task.max_price}"

        # 5. Фильтрация по словам (filter_words)
        title_lower = cls._normalize(item.title)

        if task.filter_words:
            clean_words = [cls._normalize(w) for w in task.filter_words if w.strip()]

            if task.filter_mode == "exclude":
                # Минус-слова: если хоть одно слово есть в названии — отбрасываем
                for bad_word in clean_words:
                    # Поиск как подстроки или отдельного слова
                    if re.search(r'\b' + re.escape(bad_word) + r'\b', title_lower) or bad_word in title_lower:
                        return False, f"Содержит минус-слово: '{bad_word}'"

            elif task.filter_mode == "include":
                # Плюс-слова: хотя бы одно ключевое слово должно присутствовать
                has_match = any(
                    (re.search(r'\b' + re.escape(w) + r'\b', title_lower) or w in title_lower)
                    for w in clean_words
                )
                if not has_match:
                    return False, f"Не содержит ни одного из обязательных слов: {clean_words}"

        return True, None
