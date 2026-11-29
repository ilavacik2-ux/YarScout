"""
Главный входной файл Telegram-бота RapiraParser.
Запускает бота (Aiogram 3) и фоновый воркер сбора объявлений.
"""
import asyncio
import logging
import sys
import os

# Добавляем корневую директорию проекта в sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import BOT_TOKEN, DB_FILE, POLL_INTERVAL
from bot.storage import BotStorage
from bot.handlers import router
from bot.worker import BotWorker
from core import RapiraBrain, ProxyManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("RapiraBot")


async def main():
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        print("\n" + "=" * 60)
        print("❌ ОШИБКА: Telegram Bot Token не настроен!")
        print("=" * 60)
        print("1. Получите токен у официального бота Telegram: @BotFather")
        print("2. Откройте файл .env в папке rapira_engine")
        print("3. Вставьте ваш токен в строку:")
        print("   BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz")
        print("=" * 60 + "\n")
        return

    # 1. Инициализация хранилища
    storage = BotStorage(DB_FILE)
    logger.info(f"Хранилище данных загружено: {DB_FILE}")

    # 2. Инициализация прокси и ядра
    proxy_manager = ProxyManager()
    proxies_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "proxies.txt")
    if os.path.exists(proxies_file):
        with open(proxies_file, "r", encoding="utf-8") as f:
            for line in f:
                p = line.strip()
                if p and not p.startswith("#"):
                    proxy_manager.add_proxy(p)
    logger.info(f"Загружено {proxy_manager.total_count} прокси.")

    brain = RapiraBrain(proxy_manager=proxy_manager)

    # 3. Инициализация бота и диспетчера
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    # Передаем хранилище в хендлеры
    dp["storage"] = storage

    # Регистрация маршрутов
    dp.include_router(router)

    # 4. Запуск фонового воркера мониторинга
    worker = BotWorker(bot=bot, storage=storage, brain=brain)
    worker_task = asyncio.create_task(worker.run_worker(interval=POLL_INTERVAL))

    logger.info("⚔️ Бот «РапираПарсер» успешно запущен и готов к работе!")

    try:
        # Удаляем вебхуки и запускаем polling
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        worker.stop()
        worker_task.cancel()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Работа бота завершена.")
