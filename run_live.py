"""
Скрипт для живого запуска мониторинга и тестирования с прокси.
Использование:
    python run_live.py --url "https://www.avito.ru/..." [--proxy "http://user:pass@ip:port"] [--interval 5]
"""
import argparse
import time
import sys
import os
import logging

# Настройка красивого логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("LiveRunner")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import (
    SearchTask,
    ProxyManager,
    Deduplicator,
    RapiraBrain,
    AvitoBlockException
)


def main():
    parser = argparse.ArgumentParser(description="Rapira Engine Live Runner")
    parser.add_argument("--url", type=str, default="https://www.avito.ru/moskva/telefony/apple-ASgBAgICAURKtA~mAQ",
                        help="Ссылка поиска на Авито")
    parser.add_argument("--proxy", type=str, default=None,
                        help="Строка прокси (например: http://login:pass@ip:port)")
    parser.add_argument("--proxy-file", type=str, default="proxies.txt",
                        help="Файл со списком прокси (по одной на строку)")
    parser.add_argument("--interval", type=int, default=10,
                        help="Интервал проверки в секундах")
    parser.add_argument("--shops", action="store_true", default=False,
                        help="Отсекать магазины (только частники)")
    parser.add_argument("--words", type=str, default="",
                        help="Минус-слова через запятую (например: 'копия,не включается,разбит')")

    args = parser.parse_args()

    # 1. Загрузка прокси
    proxy_manager = ProxyManager()
    if args.proxy:
        proxy_manager.add_proxy(args.proxy)
        logger.info(f"Добавлен прокси из аргументов: {args.proxy}")
    elif os.path.exists(args.proxy_file):
        with open(args.proxy_file, "r", encoding="utf-8") as f:
            for line in f:
                p = line.strip()
                if p and not p.startswith("#"):
                    proxy_manager.add_proxy(p)
        logger.info(f"Загружено {proxy_manager.total_count} прокси из файла {args.proxy_file}")
    else:
        logger.warning("Прокси не указаны. Запросы будут выполняться напрямую (может быть заблокировано WAF).")

    # 2. Формирование задачи
    minus_words = [w.strip() for w in args.words.split(",") if w.strip()]
    task = SearchTask(
        id=1,
        name="Тестовый поиск",
        url=args.url,
        filter_shops=args.shops,
        filter_words=minus_words,
        filter_mode="exclude",
        ignore_vas=True
    )

    logger.info(f"Настройка задачи: URL={task.url}")
    logger.info(f"Фильтр магазинов: {task.filter_shops}, Минус-слова: {task.filter_words}")

    # 3. Инициализация Brain
    brain = RapiraBrain(proxy_manager=proxy_manager)

    print("\n" + "=" * 60)
    print("🚀 МОНИТОРИНГ ЗАПУЩЕН (Нажмите Ctrl+C для остановки)")
    print("=" * 60 + "\n")

    cycle = 1
    try:
        while True:
            logger.info(f"--- Цикл проверки #{cycle} ---")
            try:
                alerts = brain.process_task(task)
                if alerts:
                    print(f"\n🔔 НАЙДЕНО {len(alerts)} НОВЫХ ОБЪЯВЛЕНИЙ:")
                    for idx, a in enumerate(alerts, 1):
                        print(f"\n[Лот #{idx}] ID: {a['item_id']} | {a['title']}")
                        print(f"💰 Цена: {a['price']} ₽")
                        print(f"🔗 Ссылка: {a['item'].url}")
                        print(f"🖼 Фото: {a['photo_url']}")
                else:
                    logger.info("Новых объявлений нет.")
            except AvitoBlockException as e:
                logger.error(f"Блокировка WAF: {e}")
                logger.info("Для обхода защиты используйте --proxy 'http://user:pass@ip:port' или заполните proxies.txt")
            except Exception as e:
                logger.error(f"Непредвиденная ошибка цикла: {e}")

            cycle += 1
            time.sleep(args.interval)

    except KeyboardInterrupt:
        print("\n🛑 Мониторинг остановлен пользователем.")


if __name__ == "__main__":
    main()
