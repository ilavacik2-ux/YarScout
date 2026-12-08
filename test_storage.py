"""Storage contracts. All files and PostgreSQL instances used here are disposable."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet
from bot.storage import BotStorage


class FileStorageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name, "storage.json")
        env = patch.dict(os.environ, {"DATABASE_URL": "", "STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode()})
        env.start()
        self.addCleanup(env.stop)

    def store(self):
        return BotStorage(str(self.path))

    def test_existing_file_is_encrypted_and_preserved_on_restart(self):
        self.path.write_text(json.dumps({"users": {"8": {"user_id": 8, "username": "private_name", "balance": 5}}}))
        store = self.store()
        self.assertEqual(store.get_user_info(8)["balance"], 5)
        self.assertNotIn(b"private_name", self.path.read_bytes())
        self.assertEqual(self.store().get_user_info(8)["username"], "private_name")

    def test_corruption_stops_startup(self):
        self.path.write_bytes(b"broken")
        with self.assertRaises(ValueError):
            self.store()
        self.assertEqual(self.path.read_bytes(), b"broken")

    def test_parallel_redeems_and_duplicate_creation_preserve_cap(self):
        store = self.store()
        store.create_promo("gift", "balance", 15, 2)
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(lambda uid: self.store().redeem_promo(uid, "GIFT")["ok"], [1, 1, 2, 3, 4, 5]))
        self.assertEqual(sum(outcomes), 2)
        with self.assertRaises(ValueError):
            store.create_promo("gift", "balance", 99)
        self.assertEqual(sum(store.get_user_info(i)["balance"] for i in range(1, 6)), 30)

    def test_codes_consumed_sessions_expire_and_revoke(self):
        store = self.store()
        code = store.create_auth_code(42)
        with ThreadPoolExecutor(max_workers=4) as pool:
            sessions = [s for s in pool.map(lambda _: self.store().verify_auth_code(code), range(4)) if s]
        self.assertEqual(len(sessions), 1)
        token = sessions[0]["token"]
        self.assertEqual(store.get_user_by_session(token), 42)
        with patch("time.time", return_value=4200000000):
            self.assertIsNone(store.get_user_by_session(token))
        store.revoke_session(token)
        self.assertIsNone(store.get_user_by_session(token))

    def test_owner_scoped_task_access(self):
        store = self.store()
        tid = store.add_task(8, 8, "mine", "https://example.test")
        self.assertIsNone(store.get_task(tid, owner_id=9))
        self.assertFalse(store.set_task_status(tid, False, owner_id=9))
        self.assertFalse(store.delete_task(tid, owner_id=9))
        self.assertTrue(store.get_task(tid, owner_id=8)["is_active"])

    def test_trial_expiry_applies_to_running_radars_and_survives_login_and_plan_changes(self):
        store = self.store()
        since = 1700000000
        deadline = since + 48 * 3600
        with patch("bot.storage.time.time", return_value=since):
            store.register_user(7, "first", "Анна")
            radar = store.add_task(7, 7, "one", "https://example.test")
            store.add_task(7, 7, "two", "https://example.test")
            self.assertFalse(store.can_add_radar(7))
        with patch("bot.storage.time.time", return_value=deadline - 0.1):
            self.assertEqual(len(store.get_all_active_search_tasks()), 2)
            self.assertEqual(store.get_user_plan(7)["status"], "trial")
        with patch("bot.storage.time.time", return_value=deadline):
            store = self.store()
            store.create_auth_code(7, "renamed", "Анна")
            info = store.get_user_info(7)
            self.assertEqual(info["first_name"], "Анна")
            self.assertEqual(info["plan"]["trial_ends_at"], deadline)
            self.assertEqual(info["plan"]["status"], "expired")
            self.assertFalse(store.can_add_radar(7))
            self.assertFalse(store.get_task(radar)["is_active"])
            self.assertEqual(store.get_all_users_summary()[0]["radars_active"], 0)
            self.assertEqual(store.get_all_active_search_tasks(), [])
            self.assertFalse(store.add_alert(7, {"task_id": radar}, require_active=True))
            self.assertTrue(store.set_task_status(radar, False, owner_id=7))
            with self.assertRaisesRegex(ValueError, "Пробный"):
                store.set_task_status(radar, True, owner_id=7)
            with self.assertRaisesRegex(ValueError, "Пробный"):
                store.set_all_task_status(7, True)
            with self.assertRaisesRegex(ValueError, "Пробный"):
                store.add_task(7, 7, "three", "https://example.test")
            store.create_promo("UPGRADE", "plan", "pro")
            self.assertTrue(store.redeem_promo(7, "UPGRADE")["ok"])
            self.assertEqual(store.get_user_plan(7)["status"], "paid")
            self.assertEqual(store.set_all_task_status(7, True), 2)
            self.assertTrue(store.add_alert(7, {"task_id": radar}, require_active=True))
            store.set_user_plan(7, "free")
            self.assertEqual(store.get_user_plan(7)["status"], "expired")

    def test_downgrade_respects_concurrent_radar_limit_and_master_toggle_is_atomic(self):
        store = self.store()
        store.set_user_plan(7, "pro")
        ids = [store.add_task(7, 7, name, "https://example.test") for name in ("a", "b", "c")]
        store.set_user_plan(7, "free")
        self.assertEqual([r.id for r in store.get_all_active_search_tasks()], ids[:2])
        self.assertFalse(store.add_alert(7, {"task_id": ids[2]}, require_active=True))
        store.set_all_task_status(7, False)
        with self.assertRaisesRegex(ValueError, "лимит"):
            store.set_all_task_status(7, True)
        self.assertTrue(all(not t["is_active"] for t in store.get_user_tasks(7)))
        store.set_task_status(ids[2], True, owner_id=7)
        self.assertEqual([r.id for r in store.get_all_active_search_tasks()], ids[2:])

    def test_legacy_registration_date_is_reused_and_missing_date_cannot_restart_a_trial(self):
        self.path.write_text(json.dumps({"users": {
            "7": {"user_id": 7, "created_at": 1660000000},
            "8": {"user_id": 8, "created_at": "bad date"},
            "9": {"user_id": 9, "plan": "team"},
        }}))
        store = self.store()
        store.register_user(7, "renamed")
        store.register_user(8)
        self.assertEqual(store.get_user_plan(7)["trial_ends_at"], 1660000000 + 72 * 3600)
        self.assertEqual(store.get_user_plan(7)["status"], "expired")
        self.assertEqual(store.get_user_plan(8)["status"], "expired")
        self.assertIsNone(store.get_user_plan(8)["trial_ends_at"])
        self.assertEqual(store.get_user_plan(9)["status"], "paid")
        self.assertEqual(len(store.get_all_users_summary()), 3)

    def test_purchase_plan_from_balance(self):
        store = self.store()
        store.register_user(15, "buyer")
        fail = store.purchase_plan_from_balance(15, "pro")
        self.assertFalse(fail["ok"])
        store.add_balance(15, 2000)
        ok = store.purchase_plan_from_balance(15, "pro")
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["balance"], 510)
        self.assertEqual(store.get_user_plan(15)["name"], "pro")

    def test_five_device_limit_and_revocation(self):
        store = self.store()
        devices = []
        for idx in range(5):
            code = store.create_auth_code(25, "devuser")
            res = store.verify_auth_code(code, device_name=f"Device {idx + 1}", ip="127.0.0.1")
            self.assertIn("token", res)
            devices.append(res)
        self.assertEqual(len(store.list_user_devices(25)), 5)

        sixth_code = store.create_auth_code(25, "devuser")
        blocked = store.verify_auth_code(sixth_code, device_name="Device 6", ip="127.0.0.1")
        self.assertEqual(blocked["error"], "device_limit")
        self.assertEqual(blocked["limit"], 5)

        self.assertTrue(store.revoke_device(25, devices[0]["device_id"]))
        self.assertIsNone(store.get_user_by_session(devices[0]["token"]))
        self.assertEqual(len(store.list_user_devices(25)), 4)

        retry_code = store.create_auth_code(25, "devuser")
        res6 = store.verify_auth_code(retry_code, device_name="Device 6", ip="127.0.0.1")
        self.assertIn("token", res6)
        self.assertEqual(store.revoke_all_devices(25), 5)
        self.assertEqual(store.list_user_devices(25), [])

    def test_subscription_countdown_and_auto_renew(self):
        store = self.store()
        store.register_user(35, "subuser")
        free_plan = store.get_user_plan(35)
        self.assertEqual(free_plan["status"], "trial")
        self.assertGreaterEqual(free_plan["days_left"], 1)
        self.assertFalse(free_plan["auto_renew"])

        store.add_balance(35, 25000)
        res = store.purchase_plan_from_balance(35, "pro", months=6)
        self.assertTrue(res["ok"])
        paid_plan = store.get_user_plan(35)
        self.assertEqual(paid_plan["status"], "paid")
        self.assertIsNotNone(paid_plan["plan_expires_at"])
        self.assertGreaterEqual(paid_plan["days_left"], 179)

        self.assertTrue(store.set_auto_renew(35, True))
        self.assertTrue(store.get_user_plan(35)["auto_renew"])
        self.assertFalse(store.set_auto_renew(35, False))
        self.assertFalse(store.get_user_plan(35)["auto_renew"])

