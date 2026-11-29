"""
Модели данных ядра Rapira Engine.
"""
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime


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
