"""
Модуль дедупликации (Deduplicator).
Предотвращает повторную отправку уже просмотренных объявлений.
Поддерживает работу через Redis или локальный быстрый In-Memory кэш с TTL.
"""
import time
from typing import Set, Dict, Optional


class Deduplicator:
    def __init__(self, redis_client=None, default_ttl: int = 86400 * 7):
        """
        :param redis_client: Экземпляр redis.Redis (если доступен)
        :param default_ttl: Время жизни записи (по умолчанию 7 дней)
        """
        self.redis = redis_client
        self.default_ttl = default_ttl
        # Локальный fallback-кэш: key -> expiration_timestamp
        self._memory_cache: Dict[str, float] = {}

    def _make_key(self, task_id: int, item_id: str) -> str:
        return f"seen:{task_id}:{item_id}"

    def is_seen(self, task_id: int, item_id: str) -> bool:
        """Проверяет, было ли объявление уже обработано для данной задачи."""
        key = self._make_key(task_id, item_id)

        if self.redis:
            try:
                return bool(self.redis.exists(key))
            except Exception:
                pass  # Fallback к памяти при сетевом сбое Redis

        # In-memory проверка
        now = time.time()
        exp = self._memory_cache.get(key)
        if exp is not None:
            if exp > now:
                return True
            else:
                del self._memory_cache[key]
        return False

    def mark_seen(self, task_id: int, item_id: str) -> None:
        """Помечает объявление как обработанное."""
        key = self._make_key(task_id, item_id)

        if self.redis:
            try:
                self.redis.set(key, 1, ex=self.default_ttl)
                return
            except Exception:
                pass

        # In-memory сохранение (ограничиваем рост словаря при долгой работе)
        if len(self._memory_cache) > 50000:
            self.cleanup_expired()
        self._memory_cache[key] = time.time() + self.default_ttl

    def cleanup_expired(self) -> None:
        """Очистка устаревших ключей из локальной памяти."""
        now = time.time()
        self._memory_cache = {k: v for k, v in self._memory_cache.items() if v > now}
