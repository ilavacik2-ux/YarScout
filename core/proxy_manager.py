"""
Модуль управления пулом прокси (ProxyManager).
Отвечает за ротацию, контроль работоспособности и отсеивание заблокированных IP.
"""
import time
import random
import logging
from typing import List, Optional, Dict

logger = logging.getLogger("ProxyManager")


class ProxyManager:
    def __init__(self, proxy_list: Optional[List[str]] = None, cooldown_seconds: int = 180):
        """
        :param proxy_list: Список строк вида "http://user:pass@ip:port" или "socks5://ip:port"
        :param cooldown_seconds: Время бана прокси при получении 429 / 403
        """
        self.proxies: List[str] = [p.strip() for p in (proxy_list or []) if p.strip()]
        self.cooldown_seconds = cooldown_seconds
        # Словарь прокси -> timestamp окончания штрафа
        self._penalized: Dict[str, float] = {}
        self._current_index = 0

    def add_proxy(self, proxy_str: str) -> None:
        p = proxy_str.strip()
        if p and p not in self.proxies:
            self.proxies.append(p)

    def get_proxy(self) -> Optional[str]:
        """Возвращает следующий рабочий прокси с учетом штрафов."""
        if not self.proxies:
            return None

        now = time.time()
        # Очищаем просроченные штрафы
        self._penalized = {p: until for p, until in self._penalized.items() if until > now}

        available = [p for p in self.proxies if p not in self._penalized]

        if not available:
            logger.warning("Все прокси находятся в кулдауне! Берем прокси с минимальным штрафом.")
            # Берем тот, чей штраф истекает раньше всех
            best_proxy = min(self._penalized.keys(), key=lambda p: self._penalized[p])
            return best_proxy

        # Round-robin ротация среди доступных
        self._current_index = (self._current_index + 1) % len(available)
        return available[self._current_index]

    def report_failure(self, proxy: Optional[str], status_code: int = 0, error: str = "") -> None:
        """Регистрирует ошибку запроса для прокси и временно исключает его."""
        if not proxy or proxy not in self.proxies:
            return

        ban_time = self.cooldown_seconds
        if status_code in (429, 403):
            ban_time = self.cooldown_seconds * 2  # Удвоенный кулдаун для блокировок WAF

        self._penalized[proxy] = time.time() + ban_time
        logger.warning(f"Прокси {proxy} оштрафован на {ban_time}с. Код: {status_code}. Ошибка: {error}")

    def report_success(self, proxy: Optional[str]) -> None:
        """Снимает штраф при успешном ответе."""
        if proxy and proxy in self._penalized:
            del self._penalized[proxy]

    @property
    def total_count(self) -> int:
        return len(self.proxies)

    @property
    def active_count(self) -> int:
        now = time.time()
        return len([p for p in self.proxies if self._penalized.get(p, 0) <= now])
