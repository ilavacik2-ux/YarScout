"""
Комплексный тест ядра (Brain) системы Rapira Engine.
Проверяет все уровни логики: парсинг, дедупликацию, фильтрацию и форматирование алертов.
"""
import sys
import os
import json
import urllib.parse
from typing import Dict, Any

# Добавляем родительскую директорию в sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import (
    AdItem,
    SellerInfo,
    SearchTask,
    FilterEngine,
    Deduplicator,
    TelegramAlertFormatter,
    AvitoParser,
    RapiraBrain,
    ProxyManager,
    AvitoBlockException
)


def run_unit_tests():
    print("=" * 60)
    print("🚀 1. ТЕСТИРОВАНИЕ ДВИЖКА ФИЛЬТРАЦИИ (FilterEngine)")
    print("=" * 60)

    task = SearchTask(
        id=1,
        name="iPhone 15 Pro Казань",
        url="https://www.avito.ru/kazan/telefony/apple-ASgBAgICAURKtA~mAQ",
        filter_shops=True,
        filter_words=["копия", "запчасти", "разбит", "восстановленный"],
        filter_mode="exclude",
        ignore_vas=True,
        blocked_sellers=["bad_seller_999"],
        min_price=60000,
        max_price=100000
    )

    # Тест 1: Идеальный лот от частника
    good_item = AdItem(
        id="1001",
        title="Apple iPhone 15 Pro 128Gb Natural Titanium идеал",
        price=75000,
        price_formatted="75 000 ₽",
        url="https://www.avito.ru/kazan/telefony/apple_iphone_15_pro_1001",
        location="Казань",
        metro="Площадь Тукая",
        seller=SellerInfo(id="user_123", name="Айдар", is_shop=False, rating=5.0)
    )

    ok, reason = FilterEngine.matches_task(good_item, task)
    assert ok, f"Хороший лот должен пройти! Причина отказа: {reason}"
    print("✅ Тест 1 пройден: Чистый лот от частника успешно одобрен.")

    # Тест 2: Лот с минус-словом "копия"
    copy_item = AdItem(
        id="1002",
        title="iPhone 15 Pro 128Gb отличная копия 1 в 1",
        price=65000,
        price_formatted="65 000 ₽",
        url="https://www.avito.ru/kazan/telefony/iphone_copy_1002",
        seller=SellerInfo(id="user_456", name="Продавец", is_shop=False)
    )
    ok, reason = FilterEngine.matches_task(copy_item, task)
    assert not ok and "минус-слово" in reason
    print(f"✅ Тест 2 пройден: Минус-слово отсеяно ({reason}).")

    # Тест 3: Лот от магазина
    shop_item = AdItem(
        id="1003",
        title="iPhone 15 Pro 128Gb Blue",
        price=78000,
        price_formatted="78 000 ₽",
        url="https://www.avito.ru/kazan/telefony/shop_1003",
        seller=SellerInfo(id="shop_777", name="iStore Казань", is_shop=True)
    )
    ok, reason = FilterEngine.matches_task(shop_item, task)
    assert not ok and "магазин" in reason
    print(f"✅ Тест 3 пройден: Коммерческий магазин отсеян ({reason}).")

    # Тест 4: Продавец в ЧС
    blocked_item = AdItem(
        id="1004",
        title="iPhone 15 Pro 256Gb",
        price=82000,
        price_formatted="82 000 ₽",
        url="https://www.avito.ru/kazan/telefony/blocked_1004",
        seller=SellerInfo(id="bad_seller_999", name="Мошенник", is_shop=False)
    )
    ok, reason = FilterEngine.matches_task(blocked_item, task)
    assert not ok and "черном списке" in reason
    print(f"✅ Тест 4 пройден: Черный список сработал ({reason}).")

    # Тест 5: Поднятое (не новое) объявление VAS
    vas_item = AdItem(
        id="1005",
        title="iPhone 15 Pro 128Gb Black",
        price=72000,
        price_formatted="72 000 ₽",
        url="https://www.avito.ru/kazan/telefony/vas_1005",
        is_vas=True,
        seller=SellerInfo(id="user_888", name="Артур", is_shop=False)
    )
    ok, reason = FilterEngine.matches_task(vas_item, task)
    assert not ok and "поднятое" in reason
    print(f"✅ Тест 5 пройден: Поднятое объявление (VAS) отсеяно ({reason}).")

    print("\n" + "=" * 60)
    print("⚡ 2. ТЕСТИРОВАНИЕ ДЕДУПЛИКАЦИИ (Deduplicator)")
    print("=" * 60)

    dedup = Deduplicator()
    assert not dedup.is_seen(task.id, "1001"), "Лот 1001 должен быть новым"
    dedup.mark_seen(task.id, "1001")
    assert dedup.is_seen(task.id, "1001"), "Лот 1001 должен быть помечен как виденный"
    assert not dedup.is_seen(task.id, "1002"), "Лот 1002 должен быть новым"
    print("✅ Дедупликатор работает: дубли исключаются за 0 миллисекунд.")

    print("\n" + "=" * 60)
    print("📱 3. ТЕСТИРОВАНИЕ ФОРМАТИРОВАНИЯ АЛЕРТОВ (TelegramAlertFormatter)")
    print("=" * 60)

    msg_html = TelegramAlertFormatter.format_message(good_item, task)
    keyboard = TelegramAlertFormatter.format_keyboard(good_item, task)

    print("Пример сообщения для Telegram:")
    print("-" * 40)
    print(msg_html)
    print("-" * 40)
    print("Кнопки:", json.dumps(keyboard, ensure_ascii=False, indent=2))
    assert "⚡ <b>Новое объявление!</b>" in msg_html
    assert keyboard[0][0]["url"] == good_item.url
    print("✅ Форматирование карточки и кнопок работает корректно.")

    print("\n" + "=" * 60)
    print("🔍 4. ТЕСТИРОВАНИЕ ИЗВЛЕЧЕНИЯ ИЗ __initialData__ (AvitoParser)")
    print("=" * 60)

    # Имитируем реальную структуру window.__initialData__
    mock_payload = {
        "@avito/bx-single-page:1.0.0": {
            "data": {
                "catalog": {
                    "items": [
                        {
                            "id": 99887766,
                            "title": "Sony PlayStation 5 с дисководом новая",
                            "priceDetailed": {"value": 45000, "string": "45 000 ₽"},
                            "urlPath": "/moskva/igry_pristavki_i_programmy/ps5_99887766",
                            "images": [{"640x480": "https://img.avito.st/image/1/testps5.jpg"}],
                            "geo": {"geoReferences": [{"content": "Москва, ЦАО"}]},
                            "seller": {"id": 554433, "name": "Михаил", "isCompany": False, "score": 4.9}
                        }
                    ]
                }
            }
        }
    }

    encoded_str = urllib.parse.quote(json.dumps(mock_payload))
    mock_html = f'<html><head><script>window.__initialData__ = "{encoded_str}";</script></head><body></body></html>'

    parser = AvitoParser()
    extracted_json = parser.parse_initial_data(mock_html)
    assert extracted_json is not None, "JSON должен быть успешно извлечен из HTML"
    items = parser.extract_items_from_json(extracted_json)

    assert len(items) == 1, f"Ожидался 1 элемент, получено {len(items)}"
    ps5 = items[0]
    assert ps5.id == "99887766"
    assert ps5.title == "Sony PlayStation 5 с дисководом новая"
    assert ps5.price == 45000
    assert ps5.seller.name == "Михаил"
    assert not ps5.seller.is_shop
    print(f"✅ Извлечение из __initialData__ прошло успешно: {ps5.title} за {ps5.price_formatted}")

    print("\n" + "=" * 60)
    print("🎉 ВСЕ МОДУЛЬНЫЕ ТЕСТЫ ЯДРА УСПЕШНО ПРОЙДЕНЫ!")
    print("=" * 60)


if __name__ == "__main__":
    run_unit_tests()
