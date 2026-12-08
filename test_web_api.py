"""Isolated API contract tests using a temporary store and a local aiohttp fixture."""
import base64
import hashlib
import hmac
import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from cryptography.fernet import Fernet
from aiohttp import CookieJar
from aiohttp.test_utils import TestClient, TestServer

from bot.api import create_api_app, validate_telegram_init_data
from bot.storage import BotStorage


def signed_init_data(uid, date, **telegram_user):
    values = {"auth_date": str(date), "user": json.dumps({"id": uid, **telegram_user})}
    check = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    key = hmac.digest(b"WebAppData", b"fixture", "sha256")
    return urlencode(dict(values, hash=hmac.digest(key, check.encode(), "sha256").hex()))


class TelegramIdentityTest(unittest.TestCase):
    def test_signed_identity_expires(self):
        now = int(time.time())
        self.assertEqual(validate_telegram_init_data(signed_init_data(12, now), "fixture"), 12)
        for date in (now - 86401, now + 3600):
            with self.subTest(date=date):
                self.assertIsNone(validate_telegram_init_data(signed_init_data(12, date), "fixture"))
        self.assertIsNone(validate_telegram_init_data(signed_init_data(0, now), "fixture"))


class WebApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"DATABASE_URL": "", "STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode()})
        env.start()
        self.addCleanup(env.stop)
        self.storage = BotStorage(str(Path(directory.name) / "store.json"))
        self.storage.register_user(12, "fixture")
        digest = hashlib.pbkdf2_hmac("sha256", b"fixture credential", b"salt", 200000).hex()
        self.settings = {"admin_password_hash": "pbkdf2_sha256$salt$" + digest}
        self.client = await self.make_client()
        self.origin = {"Origin": str(self.client.make_url("/").origin())}

    async def make_client(self, **overrides):
        app = create_api_app(self.storage, "fixture", **self.settings, **overrides)
        client = TestClient(TestServer(app), cookie_jar=CookieJar(unsafe=True))
        await client.start_server()
        self.addAsyncCleanup(client.close)
        return client

    async def login_user(self):
        code = self.storage.create_auth_code(12)
        response = await self.client.post("/api/auth/code", json={"code": code}, headers=self.origin)
        self.assertEqual(response.status, 200)
        return response

    async def login_admin(self):
        response = await self.client.post("/api/admin/login", json={"credential": "fixture credential"}, headers=self.origin)
        self.assertEqual(response.status, 200)
        return response

    async def test_landing_allows_only_its_embedded_script_and_video(self):
        landing = await self.client.get("/landing/")
        self.assertEqual(landing.status, 200)
        html = await landing.text()
        script = re.search(r"<script>(.*?)</script>", html, re.DOTALL).group(1)
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        policy = landing.headers["Content-Security-Policy"]
        self.assertIn(f"script-src 'sha256-{digest}';", policy)
        self.assertIn("media-src https://d8j0ntlcm91z4.cloudfront.net/", policy)
        self.assertIn("Находки Avito", html)
        root = await self.client.get("/")
        self.assertEqual(root.status, 200)
        self.assertIn('id="quickRadarForm"', await root.text())
        self.assertNotIn(digest, root.headers["Content-Security-Policy"])

    async def test_glass_landing_serves_bundle_with_scoped_video_policy(self):
        response = await self.client.get("/glass/")
        self.assertEqual(response.status, 200)
        html = await response.text()
        script = re.search(r'<script type="module"[^>]+src="(/glass/assets/[^"]+)"', html)
        self.assertIsNotNone(script)
        self.assertEqual((await self.client.get(script.group(1))).status, 200)
        video = "hf_20260508_064122_c4750c0e-7476-4b44-94a2-a85a65c63bf2.mp4"
        self.assertIn(video, response.headers["Content-Security-Policy"])
        for path in ("/", "/landing/"):
            other_page = await self.client.get(path)
            self.assertNotIn(video, other_page.headers["Content-Security-Policy"])

    async def test_signed_out_state_and_writes(self):
        self.storage.add_task(12, 12, "private", "https://www.avito.ru/moskva")
        response = await self.client.get("/api/state")
        state = await response.json()
        self.assertEqual(state["user"], {"is_linked": False})
        self.assertEqual(state["radars"], [])
        self.assertIn("plans", state)
        self.assertNotIn("proxies_count", state)
        self.assertEqual((await self.client.post("/api/radar/toggle", json={"active": False})).status, 401)
        self.assertTrue(self.storage.get_task(1)["is_active"])

    async def test_session_lifecycle(self):
        response = await self.login_user()
        self.assertNotIn("token", await response.json())
        self.assertTrue(any(cookie["httponly"] for cookie in response.cookies.values()))
        state = await (await self.client.get("/api/state")).json()
        self.assertEqual(state["user"]["user_id"], 12)
        token = next(iter(response.cookies.values())).value
        response = await self.client.post("/api/auth/logout", headers=self.origin)
        self.assertEqual(response.status, 200)
        self.assertIsNone(self.storage.get_user_by_session(token))
        state = await (await self.client.get("/api/state")).json()
        self.assertFalse(state["user"]["is_linked"])

    async def test_blocked_telegram_identity(self):
        self.storage.set_user_active(12, False)
        response = await self.client.get("/api/state", headers={"X-Telegram-Init-Data": signed_init_data(12, int(time.time()))})
        self.assertEqual(response.status, 403)

    async def test_verified_telegram_profile_and_original_registration_date(self):
        signed = signed_init_data(21, int(time.time()), username="pilot", first_name="Аня")
        headers = {"X-Telegram-Init-Data": signed}
        first = await (await self.client.get("/api/state", headers=headers)).json()
        self.assertEqual(first["user"]["first_name"], "Аня")
        self.assertEqual(first["user"]["username"], "pilot")
        self.assertGreater(first["user"]["created_at"], 0)
        self.assertEqual(first["plan"]["status"], "trial")
        tampered = signed.replace("pilot", "other")
        self.assertEqual((await self.client.get("/api/state", headers={"X-Telegram-Init-Data": tampered})).status, 401)
        updated = signed_init_data(21, int(time.time()), username="pilot2", first_name="Анна")
        second = await (await self.client.get("/api/state", headers={"X-Telegram-Init-Data": updated})).json()
        self.assertEqual(second["user"]["first_name"], "Анна")
        self.assertEqual(second["user"]["created_at"], first["user"]["created_at"])
        await self.login_admin()
        users = (await (await self.client.get("/api/admin/overview")).json())["users"]
        row = next(u for u in users if u["user_id"] == 21)
        self.assertEqual(row["created_at"], first["user"]["created_at"])

    async def test_expired_trial_disables_preview_and_activation_until_upgrade(self):
        radar = self.storage.add_task(12, 12, "first", "https://www.avito.ru/moskva")
        preview = f"/api/radars/{radar}/test"
        deadline = self.storage.get_user_plan(12)["trial_ends_at"]
        with patch("bot.storage.time.time", return_value=deadline + 1):
            await self.login_user()
            state = await (await self.client.get("/api/state")).json()
            self.assertEqual(state["plan"]["status"], "expired")
            self.assertEqual(state["active_count"], 0)
            self.assertEqual((await self.client.post(preview, headers=self.origin)).status, 403)
            self.assertEqual((await self.client.post("/api/radar/toggle", json={"active": True}, headers=self.origin)).status, 403)
            self.assertEqual((await self.client.post(f"/api/radars/{radar}/toggle", headers=self.origin)).status, 403)
            self.storage.set_user_plan(12, "pro")
            self.assertEqual((await self.client.post("/api/radar/toggle", json={"active": True}, headers=self.origin)).status, 200)
            self.assertEqual((await self.client.post(preview, headers=self.origin)).status, 503)

    async def test_mutation_contract(self):
        await self.login_user()
        path = "/api/radar/toggle"
        self.assertEqual((await self.client.post(path, json={"active": True})).status, 403)
        for payload in ({"active": "false"}, {"active": False, "extra": 0}, [], {}):
            with self.subTest(payload=payload):
                response = await self.client.post(path, json=payload, headers=self.origin)
                self.assertEqual(response.status, 400)
        response = await self.client.post(path, json={"active": False}, headers=self.origin)
        self.assertEqual(response.status, 200)
        self.assertFalse((await response.json())["active"])

    async def test_create_at_quota_after_stale_precheck(self):
        await self.login_user()
        url = "https://www.avito.ru/moskva"
        for name in ("first", "second"):
            self.storage.add_task(12, 12, name, url)
        with patch.object(self.storage, "can_add_radar", return_value=True):
            response = await self.client.post("/api/radars", json={"url": url}, headers=self.origin)
        self.assertEqual(response.status, 403)
        self.assertEqual(len(self.storage.get_user_tasks(12)), 2)

    async def test_promo_contract(self):
        await self.login_admin()
        path = "/api/admin/promos"
        payload = {"type": "balance", "value": 500, "max_uses": 2, "code": "TEST"}
        for changes in ({"value": True}, {"max_uses": 0}, {"max_uses": 10001}, {"type": "plan", "value": "free"}):
            self.assertEqual((await self.client.post(path, json=dict(payload, **changes), headers=self.origin)).status, 400)
        response = await self.client.post(path, json=payload, headers=self.origin)
        self.assertEqual(response.status, 201)
        promo = (await response.json())["promo"]
        self.assertEqual(promo["used_count"], 0)
        self.assertNotIn("used_by", promo)
        self.assertEqual((await self.client.post(path, json=payload, headers=self.origin)).status, 409)
        self.assertTrue(self.storage.redeem_promo(12, "TEST")["ok"])
        overview = await (await self.client.get("/api/admin/overview")).json()
        self.assertEqual(set(overview["plans"]), {"free", "pro", "team"})
        self.assertEqual(overview["promos"][0]["used_count"], 1)
        self.assertNotIn("used_by", overview["promos"][0])

    async def test_transport_and_headers(self):
        strict = await self.make_client(force_https=True)
        self.assertEqual((await strict.get("/api/state")).status, 403)
        proxied = await self.make_client(force_https=True, trusted_proxy_ip="127.0.0.1")
        response = await proxied.get("/api/state", headers={"X-Forwarded-Proto": "https"})
        self.assertEqual(response.status, 200)
        self.assertIn("Strict-Transport-Security", response.headers)
        response = await self.client.get("/admin")
        self.assertIn("script-src", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        error = await self.client.get("/api/admin/overview")
        self.assertEqual(error.headers["X-Content-Type-Options"], "nosniff")

    async def test_device_limit_blocks_sixth_session(self):
        for i in range(5):
            other_client = await self.make_client()
            origin = {"Origin": str(other_client.make_url("/").origin())}
            code = self.storage.create_auth_code(12)
            resp = await other_client.post(
                "/api/auth/code",
                json={"code": code},
                headers={**origin, "User-Agent": f"Mozilla/5.0 (Macintosh) Chrome/{i}"},
            )
            self.assertEqual(resp.status, 200)
        sixth_client = await self.make_client()
        origin6 = {"Origin": str(sixth_client.make_url("/").origin())}
        code6 = self.storage.create_auth_code(12)
        resp6 = await sixth_client.post("/api/auth/code", json={"code": code6}, headers=origin6)
        self.assertEqual(resp6.status, 403)
        self.assertIn("5", (await resp6.json())["error"])

    async def test_subscription_autorenew_purchase_and_device_revoke(self):
        origin = {"Origin": str(self.client.make_url("/").origin())}
        code = self.storage.create_auth_code(12, "websub")
        auth = await self.client.post("/api/auth/code", json={"code": code}, headers=origin)
        self.assertEqual(auth.status, 200)

        self.storage.add_balance(12, 5000)
        buy = await self.client.post(
            "/api/subscription/purchase",
            json={"plan": "pro", "months": 3},
            headers=origin,
        )
        self.assertEqual(buy.status, 200)
        buy_data = await buy.json()
        self.assertTrue(buy_data["ok"])
        self.assertEqual(buy_data["plan"]["name"], "pro")
        self.assertGreaterEqual(buy_data["plan"]["days_left"], 89)

        toggle = await self.client.post(
            "/api/subscription/autorenew",
            json={"enabled": True},
            headers=origin,
        )
        self.assertEqual(toggle.status, 200)
        self.assertTrue((await toggle.json())["auto_renew"])

        state_resp = await self.client.get("/api/state")
        self.assertEqual(state_resp.status, 200)
        state_data = await state_resp.json()
        self.assertTrue(state_data["plan"]["auto_renew"])
        self.assertGreaterEqual(len(state_data["devices"]), 1)

        dev_id = state_data["devices"][0]["device_id"]
        revoke = await self.client.delete(f"/api/devices/{dev_id}", headers=origin)
        self.assertEqual(revoke.status, 200)
        self.assertTrue((await revoke.json())["ok"])

