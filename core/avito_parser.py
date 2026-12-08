"""
Ядро парсера Avito (AvitoParser).
Извлекает данные из SSR JSON (__initialData__ / __NEXT_DATA__) и DOM структуры
с эмуляцией TLS отпечатка Chrome через curl_cffi.
"""
import re
import json
import urllib.parse
import logging
from typing import List, Optional, Dict, Any, Tuple
from curl_cffi import requests

from .models import AdItem, SellerInfo, valid_avito_url
from .proxy_manager import ProxyManager

logger = logging.getLogger("AvitoParser")


class AvitoBlockException(Exception):
    """Исключение при блокировке WAF / IP (код 429 или 403)"""
    pass


class AvitoParser:
    def __init__(self, proxy_manager: Optional[ProxyManager] = None, timeout: int = 15):
        self.proxy_manager = proxy_manager or ProxyManager()
        self.timeout = timeout
        self.default_headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"macOS"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
        }

    def fetch_page(self, url: str) -> Tuple[str, Optional[str]]:
        """
        Загружает страницу Авито с автоматической ротацией прокси при блокировке.
        Возвращает кортеж (html_content, used_proxy).
        """
        if not valid_avito_url(url):
            raise ValueError("Разрешены только HTTPS-ссылки на Avito")
        proxy = self.proxy_manager.get_proxy()
        proxies_dict = {"http": proxy, "https": proxy} if proxy else None

        try:
            response = requests.get(
                url,
                headers=self.default_headers,
                impersonate="chrome120",
                proxies=proxies_dict,
                allow_redirects=False,
                timeout=self.timeout
            )

            if response.status_code in (429, 403):
                self.proxy_manager.report_failure(proxy, response.status_code, "IP blocked / Captcha")
                raise AvitoBlockException(
                    f"Avito ограничил запросы (HTTP {response.status_code})."
                )

            if response.status_code != 200:
                self.proxy_manager.report_failure(proxy, response.status_code, f"Status code {response.status_code}")
                raise Exception(f"Неожиданный ответ Avito: HTTP {response.status_code}")

            # Проверка на заглушку "Доступ ограничен" в тексте даже при 200
            if "Доступ ограничен: проблема с IP" in response.text:
                self.proxy_manager.report_failure(proxy, 429, "Firewall block title in 200 OK")
                raise AvitoBlockException("Обнаружена заглушка блокировки IP в ответе Авито.")

            self.proxy_manager.report_success(proxy)
            return response.text, proxy

        except requests.RequestsError as e:
            self.proxy_manager.report_failure(proxy, 0, str(e))
            raise RuntimeError("Ошибка соединения с Avito") from None

    def parse_initial_data(self, html: str) -> Optional[Dict[str, Any]]:
        """Извлекает и декодирует JSON из window.__initialData__"""
        # Вариант 1: window.__initialData__ = "..."
        match = re.search(r'window\.__initialData__\s*=\s*["\'](.*?)["\'];', html, re.DOTALL)
        if match:
            encoded_str = match.group(1)
            decoded_str = urllib.parse.unquote(encoded_str)
            try:
                parsed = json.loads(decoded_str)
                if isinstance(parsed, dict):
                    return parsed
            except Exception as e:
                logger.error(f"Ошибка парсинга декодированного JSON __initialData__: {e}")

        # Вариант 2: <script id="__NEXT_DATA__" type="application/json">...</script>
        next_match = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
        if next_match:
            try:
                parsed = json.loads(next_match.group(1))
                if isinstance(parsed, dict):
                    return parsed
            except Exception as e:
                logger.error(f"Ошибка парсинга __NEXT_DATA__: {e}")

        return None

    def extract_items_from_json(self, data: Dict[str, Any]) -> List[AdItem]:
        """Динамический поиск и парсинг элементов каталога из JSON структуры Авито"""
        items_raw: List[Dict[str, Any]] = []

        # Поиск по ключам каталога
        for value in data.values():
            if not isinstance(value, dict):
                continue

            # Ищем блок каталога
            data_block = value.get("data")
            catalog = data_block.get("catalog") if isinstance(data_block, dict) else None
            if isinstance(catalog, dict) and isinstance(catalog.get("items"), list):
                items_raw = catalog["items"]
                break

            # Альтернативная структура в некоторых версиях API
            if isinstance(value.get("items"), list):
                items_raw = value["items"]
                break

        parsed_items: List[AdItem] = []

        for raw in items_raw:
            if not isinstance(raw, dict):
                continue
            # Пропускаем баннеры и промо-вставки без заголовка
            if not raw.get("title") or not raw.get("id"):
                continue

            item_id = str(raw["id"])
            title = str(raw["title"]).strip()

            # Извлечение цены
            price_val = 0
            price_detailed = raw.get("priceDetailed")
            if isinstance(price_detailed, dict):
                raw_val = price_detailed.get("value", 0)
                if isinstance(raw_val, (int, float)):
                    price_val = int(raw_val)
                elif isinstance(raw_val, str):
                    digits = re.sub(r"\D", "", raw_val)
                    price_val = int(digits) if digits else 0
                price_str = str(price_detailed.get("string") or f"{price_val} ₽")
            else:
                raw_price = raw.get("price")
                if isinstance(raw_price, (int, float)):
                    price_val = int(raw_price)
                    price_str = f"{price_val} ₽"
                else:
                    price_str = str(raw_price or "Цена не указана")
                    digits = re.sub(r"\D", "", price_str)
                    if digits:
                        price_val = int(digits)

            # Ссылка
            url_path = str(raw.get("urlPath") or "")
            full_url = f"https://www.avito.ru{url_path}" if url_path.startswith("/") else url_path

            # Фотографии
            images: List[str] = []
            raw_images = raw.get("images") or []
            if isinstance(raw_images, list):
                for img in raw_images:
                    if isinstance(img, dict):
                        best_size = img.get("1280x960") or img.get("640x480") or img.get("140x105")
                        if isinstance(best_size, str) and best_size:
                            images.append(best_size)
                    elif isinstance(img, str) and img:
                        images.append(img)

            # Локация и метро
            geo = raw.get("geo")
            refs = geo.get("geoReferences") if isinstance(geo, dict) else None
            first_ref = refs[0] if isinstance(refs, list) and refs else None
            location_name = str(first_ref.get("content", "")) if isinstance(first_ref, dict) else ""

            metro = raw.get("metro")
            metro_name = metro.get("name") if isinstance(metro, dict) else None

            # Продавец
            seller_raw = raw.get("seller")
            if not isinstance(seller_raw, dict):
                seller_raw = {}
            is_shop = bool(
                raw.get("isShop", False)
                or seller_raw.get("isCompany", False)
                or raw.get("company", False)
            )
            seller_id = str(seller_raw.get("id") or raw.get("userId") or "")
            seller_name = str(seller_raw.get("name") or "Частное лицо")

            seller = SellerInfo(
                id=seller_id,
                name=seller_name,
                is_shop=is_shop,
                rating=seller_raw.get("score"),
                reviews_count=seller_raw.get("summary")
            )

            # Флаг продвижения / поднятия (VAS)
            iva = raw.get("iva")
            iva_vas = iva.get("vas") if isinstance(iva, dict) else None
            is_vas = bool(iva_vas or raw.get("vas") or raw.get("isHighlight"))

            ad_item = AdItem(
                id=item_id,
                title=title,
                price=price_val,
                price_formatted=price_str,
                url=full_url,
                images=images,
                location=location_name,
                metro=metro_name,
                published_time=raw.get("sortTimeStamp") or raw.get("time"),
                is_vas=is_vas,
                seller=seller,
                raw_data=raw
            )
            parsed_items.append(ad_item)

        return parsed_items

    def parse_url(self, url: str) -> List[AdItem]:
        """Основной метод: принимает URL поиска и возвращает структурированный список объявлений"""
        html, _ = self.fetch_page(url)
        json_data = self.parse_initial_data(html)

        if not json_data:
            raise RuntimeError("Avito не вернул данные поисковой выдачи")

        return self.extract_items_from_json(json_data)
