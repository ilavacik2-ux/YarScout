"""
Модели данных ядра Rapira Engine.
"""
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from urllib.parse import urlsplit


def valid_avito_url(url: str) -> bool:
    if not isinstance(url, str) or not url or len(url) > 2048:
        return False
    if any(c.isspace() or ord(c) < 32 or c == chr(92) for c in url):
        return False
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and parts.netloc.lower() in {
            "avito.ru", "www.avito.ru", "m.avito.ru"
        }
    except ValueError:
        return False


@dataclass
class SellerInfo:
    id: str
    name: str
    is_shop: bool = False
    rating: Optional[float] = None
    reviews_count: Optional[int] = None


@dataclass
class AdItem:
    id: str
    title: str
    price: int
    price_formatted: str
    url: str
    images: List[str] = field(default_factory=list)
    location: str = ""
    metro: Optional[str] = None
    published_time: Optional[str] = None
    is_vas: bool = False  # Поднятое / рекламное объявление
    seller: Optional[SellerInfo] = None
    raw_data: Optional[Dict[str, Any]] = None

    @property
    def main_image(self) -> Optional[str]:
        return self.images[0] if self.images else None


@dataclass
class SearchTask:
    id: int
    name: str
    url: str
    filter_shops: bool = False
    filter_words: List[str] = field(default_factory=list)
    filter_mode: str = "exclude"  # "exclude" (минус-слова) или "include" (плюс-слова)
    ignore_vas: bool = True       # Игнорировать поднятые объявления
    blocked_sellers: List[str] = field(default_factory=list)
    min_price: Optional[int] = None
    max_price: Optional[int] = None
