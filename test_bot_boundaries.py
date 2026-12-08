import asyncio
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch

from cryptography.fernet import Fernet
from aiogram.filters import CommandObject
from aiogram.types import Message
from bot.handlers import cmd_start, finish_add_search
from bot.storage import BotStorage
from bot.worker import BotWorker
from core import AdItem, SearchTask, TelegramAlertFormatter
from core.models import valid_avito_url


class BotBoundaries(TestCase):
    def test_only_canonical_avito_search_urls(self):
        self.assertTrue(valid_avito_url("https://www.avito.ru/rossiya?q=телефон"))
        self.assertFalse(valid_avito_url("https://example.org/search"))
        self.assertFalse(valid_avito_url("http://www.avito.ru/"))
        self.assertFalse(valid_avito_url("https://name@avito.ru/"))
        self.assertFalse(valid_avito_url("https://avito.ru:8080/"))

    def test_telegram_format_treats_search_and_listing_as_text(self):
        task = SearchTask(1, "A < B", "https://www.avito.ru/")
        item = AdItem("abc", "A & B", 350, "350 ₽", task.url)
        result = TelegramAlertFormatter.format_message(item, task)
        self.assertIn("A &lt; B", result)
        self.assertIn("A &amp; B", result)

class RadarLifecycleTests(IsolatedAsyncioTestCase):
    async def test_registration_link_issues_private_code_and_preserves_identity(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "DATABASE_URL": "", "STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode()
        }):
            store = BotStorage(str(Path(tmp, "store.json")))
            message = Mock(spec=Message)
            message.from_user = SimpleNamespace(id=12, username=None, first_name="Аня <3")
            message.chat = SimpleNamespace(type="private")
            message.answer = AsyncMock()
            command = CommandObject(command="start", args="register")
            await cmd_start(message, store, command)
            reply = message.answer.await_args.args[0]
            self.assertIn("Аня &lt;3", reply)
            code = re.search(r"<code>([0-9]{6})</code>", reply).group(1)
            self.assertEqual(store.verify_auth_code(code)["user_id"], 12)
            self.assertIsNone(store.verify_auth_code(code))
            first = store.get_user_info(12)
            await cmd_start(message, store, command)
            self.assertEqual(store.get_user_info(12)["created_at"], first["created_at"])
            self.assertEqual(first["first_name"], "Аня <3")
            message.chat = SimpleNamespace(type="group")
            await cmd_start(message, store, command)
            self.assertNotRegex(message.answer.await_args.args[0], r"[0-9]{6}")

    async def test_quota_filled_before_final_step(self):
        url = "https://www.avito.ru/moskva"
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "DATABASE_URL": "", "STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode()
        }):
            store = BotStorage(str(Path(tmp, "store.json")))
            for name in ("first", "second"):
                store.add_task(12, 12, name, url)
            call = SimpleNamespace(from_user=SimpleNamespace(id=12), message=SimpleNamespace(chat=SimpleNamespace(id=12), edit_text=AsyncMock()),
                                   data="shops_include", answer=AsyncMock())
            state = AsyncMock()
            state.get_data.return_value = {"url": url}
            await finish_add_search(call, state, store)
            self.assertTrue(call.answer.await_args.kwargs["show_alert"])
            self.assertEqual(len(store.get_user_tasks(12)), 2)

    async def test_block_during_scan_suppresses_pending_notification(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "DATABASE_URL": "", "STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode()
        }):
            store = BotStorage(str(Path(tmp, "store.json")))
            store.add_task(12, 12, "first", "https://www.avito.ru/moskva")
            bot = AsyncMock()
            brain = Mock()
            worker = BotWorker(bot, store, brain)

            def block_during_scan(task):
                store.set_user_active(12, False)
                worker.stop()
                return [{"item_id": "42", "title": "Phone", "price": 25,
                         "message_html": "Phone", "inline_keyboard": []}]

            brain.process_task.side_effect = block_during_scan
            await asyncio.wait_for(worker.run_worker(0, 0), timeout=3)
            bot.send_message.assert_not_awaited()
            self.assertEqual(store.get_user_alerts(12), [])

    async def test_upstream_limit_is_visible_without_sending_an_alert(self):
        from core import AvitoBlockException

        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "DATABASE_URL": "", "STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        }):
            store = BotStorage(str(Path(tmp, "store.json")))
            radar = store.add_task(12, 12, "phone", "https://www.avito.ru/moskva")
            bot = AsyncMock()
            brain = Mock()
            worker = BotWorker(bot, store, brain)

            def limited(_task):
                worker.stop()
                raise AvitoBlockException("HTTP 429")

            brain.process_task.side_effect = limited
            with patch("bot.worker.asyncio.sleep", new_callable=AsyncMock) as sleep:
                await worker.run_worker(8, 0)
            sleep.assert_awaited_once_with(120)
            self.assertEqual(store.get_task(radar)["scan_status"], "source_limited")
            bot.send_message.assert_not_awaited()

    async def test_photo_failure_falls_back_to_text_and_preserves_feed(self):
        from aiogram.exceptions import TelegramBadRequest

        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "DATABASE_URL": "", "STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        }):
            store = BotStorage(str(Path(tmp, "store.json")))
            radar = store.add_task(12, 12, "phone", "https://www.avito.ru/moskva")
            bot = AsyncMock()
            bot.send_photo.side_effect = TelegramBadRequest(method=Mock(), message="Invalid photo")
            brain = Mock()
            worker = BotWorker(bot, store, brain)

            def found(_task):
                worker.stop()
                return [{"item_id": "42", "title": "Phone", "price": 25, "photo_url": "bad",
                         "message_html": "Phone", "inline_keyboard": []}]

            brain.process_task.side_effect = found
            await asyncio.wait_for(worker.run_worker(0, 0), timeout=3)
            self.assertEqual(store.get_task(radar)["scan_status"], "ok")
            self.assertEqual(store.get_user_alerts(12)[0]["item_id"], "42")
            self.assertEqual(bot.send_message.await_args.kwargs["chat_id"], 12)

    async def test_lifecycle_trial_notification_sends_card_once(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "DATABASE_URL": "", "STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        }):
            now = 1700000000
            with patch("bot.storage.time.time", return_value=now - 25 * 3600):
                store = BotStorage(str(Path(tmp, "store.json")))
                store.register_user(33, "pilot", "Тимур")
            bot = AsyncMock()
            worker = BotWorker(bot, store, Mock())
            with patch("bot.worker.time.time", return_value=now), patch("bot.storage.time.time", return_value=now):
                await worker.check_lifecycle_notifications()
                worker._last_notice_check = 0
                await worker.check_lifecycle_notifications()
            self.assertEqual(bot.send_photo.await_count, 1)
            photo_arg = bot.send_photo.await_args.kwargs["photo"]
            self.assertTrue(photo_arg.data.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_parser_handles_null_fields_safely(self):
        from core import AvitoParser
        parser = AvitoParser()
        items = parser.extract_items_from_json({
            "root": {
                "data": {
                    "catalog": {
                        "items": [
                            {
                                "id": 999,
                                "title": "Xbox Series S",
                                "priceDetailed": {"value": "21 500", "string": "21 500 ₽"},
                                "urlPath": "/moskva/igry/xbox_999",
                                "geo": {"geoReferences": []},
                                "metro": None,
                                "seller": None,
                                "iva": None,
                                "images": None,
                            }
                        ]
                    }
                }
            }
        })
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].price, 21500)
        self.assertEqual(items[0].location, "")
        self.assertIsNone(items[0].metro)
