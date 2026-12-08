"""Start the YarScout web API, optionally alongside Telegram monitoring."""
import argparse
import asyncio
import logging
from pathlib import Path

from aiohttp import web

from bot import config
from bot.api import create_api_app
from bot.storage import BotStorage
from core import ProxyManager, RapiraBrain

logger = logging.getLogger("YarScout")


def make_app(storage, brain, proxy_manager, bot_username=""):
    return create_api_app(
        storage=storage,
        bot_token=config.BOT_TOKEN,
        proxies_count=proxy_manager.total_count,
        brain=brain,
        bot_username=bot_username,
        poll_interval=config.POLL_INTERVAL,
        admin_password_hash=config.ADMIN_PASSWORD_HASH,
        force_https=config.FORCE_HTTPS,
        trusted_proxy_ip=config.TRUSTED_PROXY_IP,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-only", action="store_true", help="Запустить сайт без polling Telegram")
    args = parser.parse_args()
    storage = BotStorage(config.DB_FILE)
    proxies = Path(__file__).resolve().parents[1] / "proxies.txt"
    proxy_manager = ProxyManager()
    if proxies.is_file():
        for line in proxies.read_text().splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                proxy_manager.add_proxy(line)
    brain = RapiraBrain(proxy_manager=proxy_manager)

    if args.web_only or not config.BOT_TOKEN:
        web.run_app(make_app(storage, brain, proxy_manager), host=config.WEBAPP_HOST,
                    port=config.WEBAPP_PORT, access_log=None)
    else:
        from aiogram import Bot, Dispatcher
        from aiogram.fsm.storage.memory import MemoryStorage
        from bot.handlers import router
        from bot.worker import BotWorker

        async def run():
            async with Bot(token=config.BOT_TOKEN).context() as bot:
                me = await bot.get_me()
                app = make_app(storage, brain, proxy_manager, me.username or "")
                runner = web.AppRunner(app, access_log=None)
                await runner.setup()
                try:
                    await web.TCPSite(runner, config.WEBAPP_HOST, config.WEBAPP_PORT).start()
                    dispatcher = Dispatcher(storage=MemoryStorage())
                    dispatcher["storage"] = storage
                    dispatcher.include_router(router)
                    worker = BotWorker(bot=bot, storage=storage, brain=brain)
                    task = asyncio.create_task(worker.run_worker(interval=config.POLL_INTERVAL,
                                                                 task_delay=config.TASK_DELAY))
                    try:
                        await bot.delete_webhook()
                        await dispatcher.start_polling(bot, close_bot_session=False, polling_timeout=10)
                    finally:
                        worker.stop()
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                finally:
                    await runner.cleanup()

        asyncio.run(run())
