"""HTTP API и статика Mini App и панели управления YarScout."""
import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import re
import secrets
import time
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qsl, urlsplit

from aiohttp import web
from yarl import URL

from core.filter_engine import FilterEngine
from core.avito_parser import AvitoBlockException
from core.models import SearchTask, valid_avito_url
from .cards import render_status_card
from .storage import BotStorage, MAX_DEVICES_PER_USER, PLANS, RadarLimitReached, TrialExpired

logger = logging.getLogger("WebAppAPI")
WEBAPP_DIR = Path(__file__).resolve().parent.parent / "webapp"
# SHA-256 of the inline script in landing/index.html, checked by the API test.
LANDING_SCRIPT_HASH = "X56SOuRWA+IFh5q6UEvgVJKr9J30XYVEWiWL62/E4Us="
LANDING_VIDEO_URL = (
    "https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/"
    "hf_20260808_112712_da9d53df-6d27-4b12-bdf6-aa9dc2622bdf.mp4"
)
GLASS_VIDEO_URL = (
    "https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/"
    "hf_20260508_064122_c4750c0e-7476-4b44-94a2-a85a65c63bf2.mp4"
)
ADMIN_COOKIE_NAME = "yarscout_admin_sid"
USER_COOKIE_NAME = "yarscout_sid"
ADMIN_SESSION_TTL = 4 * 3600
USER_COOKIE_TTL = 24 * 3600
TELEGRAM_MAX_AGE = 3600
PROMO_PATTERN = re.compile(r"[A-Z0-9_-]{3,24}", re.ASCII)


def verified_telegram_user(init_data: str, bot_token: str) -> Optional[dict]:
    if not init_data or len(init_data) > 8192 or not bot_token:
        return None
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True, max_num_fields=32)
        fields = dict(pairs)
        if len(pairs) != len(fields):
            return None
        signature = fields.pop("hash")
        check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
        secret = hmac.digest(b"WebAppData", bot_token.encode(), "sha256")
        if not hmac.compare_digest(signature, hmac.digest(secret, check.encode(), "sha256").hex()):
            return None
        age = time.time() - int(fields["auth_date"])
        if not -30 <= age <= TELEGRAM_MAX_AGE:
            return None
        user = json.loads(fields["user"])
        uid = user["id"]
        if type(uid) is not int or not 0 < uid <= 2**53 - 1:
            return None
        profile = {"id": uid}
        for field in ("username", "first_name"):
            value = user.get(field)
            if isinstance(value, str) and value.strip():
                profile[field] = value.strip()
        return profile
    except (ValueError, KeyError, TypeError, RecursionError):
        return None


def validate_telegram_init_data(init_data: str, bot_token: str) -> Optional[int]:
    user = verified_telegram_user(init_data, bot_token)
    return user["id"] if user else None


def verify_password_hash(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt, expected = parts
    if not salt or not re.fullmatch(r"[a-f0-9]{64}", expected):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200000).hex()
    return hmac.compare_digest(digest, expected)


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def select_fields(record, *keys):
    return {key: record[key] for key in keys if key in record}


def public_radar(task):
    result = select_fields(task, "id", "name", "filter_shops", "filter_words", "is_active", "scan_status", "checked_at")
    result["url"] = task["url"] if valid_avito_url(task.get("url")) else ""
    return result


def display_item(record):
    result = select_fields(record, "title", "task_name", "location", "ts", "price_formatted", "is_shop", "seller_id")
    result["url"] = record["url"] if valid_avito_url(record.get("url")) else ""
    result["photo_url"] = None
    photo = record.get("photo_url")
    if isinstance(photo, str) and len(photo) <= 4096:
        try:
            url = urlsplit(photo)
            if (url.scheme == "https" and url.netloc == url.hostname
                    and (url.hostname == "avito.st" or (url.hostname or "").endswith(".avito.st"))):
                result["photo_url"] = photo
        except ValueError:
            pass
    return result


def describe_user_agent(ua: str) -> str:
    low = (ua or "").lower()
    os_name = "Устройство"
    if "iphone" in low:
        os_name = "iPhone"
    elif "ipad" in low:
        os_name = "iPad"
    elif "android" in low:
        os_name = "Android"
    elif "mac os" in low or "macintosh" in low:
        os_name = "macOS"
    elif "windows" in low:
        os_name = "Windows"
    elif "linux" in low:
        os_name = "Linux"

    browser = "Браузер"
    if "telegram" in low or "tgweb" in low:
        browser = "Telegram"
    elif "edg/" in low:
        browser = "Edge"
    elif "opr/" in low or "opera" in low:
        browser = "Opera"
    elif "yabrowser" in low:
        browser = "Yandex"
    elif "chrome" in low or "crios" in low:
        browser = "Chrome"
    elif "firefox" in low or "fxios" in low:
        browser = "Firefox"
    elif "safari" in low:
        browser = "Safari"
    return f"{os_name} · {browser}"


def public_promo(promo):
    return dict(select_fields(promo, "code", "type", "value", "max_uses"),
                used_count=len(promo.get("used_by", [])))


def require_text(value, limit, *, strip=True):
    if not isinstance(value, str) or len(value) > limit or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ApiError(400, "Недопустимое текстовое поле")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ApiError(400, "Недопустимое текстовое поле")
    value = value.strip() if strip else value
    if not value:
        raise ApiError(400, "Заполните обязательное поле")
    return value


def require_integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ApiError(400, f"Укажите целое число от {minimum} до {maximum}")
    return value


def require_bool(value):
    if type(value) is not bool:
        raise ApiError(400, "Ожидается логическое значение")
    return value


def promo_code(value):
    code = require_text(value, 24)
    if not code.isascii() or not PROMO_PATTERN.fullmatch(code.upper()):
        raise ApiError(400, "Код должен содержать от 3 до 24 латинских букв, цифр, дефисов или подчёркиваний")
    return code.upper()


def path_id(request, key):
    value = request.match_info[key]
    if not re.fullmatch(r"[1-9][0-9]{0,15}", value):
        raise ApiError(400, "Некорректный идентификатор")
    return int(value)


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


# Required / optional JSON keys. Other routes have no request body.
BODY_FIELDS = {
    "auth_code": ({"code"}, set()),
    "promo_redeem": ({"code"}, {"website"}),
    "radar_create": ({"url"}, {"name", "filter_words", "filter_mode", "filter_shops", "ignore_vas"}),
    "radar_master": ({"active"}, set()),
    "admin_login": ({"credential"}, {"website"}),
    "admin_plan": ({"plan"}, set()),
    "admin_balance": ({"amount"}, set()),
    "admin_toggle": ({"is_active"}, set()),
    "admin_create_promo": ({"code", "type", "value"}, {"max_uses"}),
    "admin_broadcast": ({"text"}, {"card_title", "card_subtitle", "card_metric", "card_caption", "card_accent"}),
    "subscription_autorenew": ({"enabled"}, set()),
    "subscription_purchase": ({"plan"}, {"months"}),
}


async def parse_body(request, route):
    if route not in BODY_FIELDS:
        if request.can_read_body and await request.read():
            raise ApiError(400, "Тело запроса не предусмотрено")
        return {}
    if request.content_type != "application/json":
        raise ApiError(415, "Ожидается application/json")
    try:
        body = json.loads((await request.read()).decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, RecursionError):
        raise ApiError(400, "Некорректный JSON")
    required, optional = BODY_FIELDS[route]
    if not isinstance(body, dict) or not required <= body.keys() <= required | optional:
        raise ApiError(400, "Некорректные поля запроса")
    if "website" in body and body["website"] != "":
        raise ApiError(403, "Запрос отклонён")
    return body


class RateLimits:
    """Bound expiring counters in this single-process aiohttp application."""
    def __init__(self):
        self.buckets = {}
        self.next_cleanup = 0

    def check(self, group, subject, limit, seconds):
        now = time.monotonic()
        if now >= self.next_cleanup:
            self.buckets = {k: v for k, v in self.buckets.items() if v[0] > now}
            self.next_cleanup = now + 60
        key = (group, subject)
        deadline, count = self.buckets.get(key, (0, 0))
        if now >= deadline:
            if key not in self.buckets and len(self.buckets) >= 16384:
                raise ApiError(429, "Слишком много запросов. Повторите позже.")
            deadline, count = now + seconds, 0
        if count >= limit:
            raise ApiError(429, "Слишком много запросов. Повторите позже.")
        self.buckets[key] = deadline, count + 1


def create_api_app(
    storage: BotStorage,
    bot_token: str,
    proxies_count: int = 0,
    brain=None,
    bot_username: str = "",
    poll_interval: int = 15,
    admin_password_hash: str = "",
    force_https: bool = False,
    trusted_proxy_ip: str = "",
) -> web.Application:
    trusted_proxy = str(ipaddress.ip_address(trusted_proxy_ip)) if trusted_proxy_ip else None
    admin_sessions = {}
    limits = RateLimits()
    scan_slots = asyncio.Semaphore(2)

    def set_transport(request):
        ip = request.remote or "unknown"
        scheme = request.scheme
        if trusted_proxy and ip == trusted_proxy:
            if request.headers.getall("X-Forwarded-Proto", []) == ["https"]:
                scheme = "https"
            forwarded = request.headers.getall("X-Forwarded-For", [])
            if len(forwarded) == 1:
                try:
                    # Only the last hop appended by the trusted proxy identifies its peer.
                    ip = str(ipaddress.ip_address(forwarded[0].rsplit(",", 1)[-1].strip()))
                except ValueError:
                    pass
        request["client_ip"] = ip
        request["scheme"] = scheme
        if force_https and scheme != "https":
            raise ApiError(403, "Требуется HTTPS")

    def get_user(request, guest_allowed):
        init_data = request.headers.get("X-Telegram-Init-Data")
        if init_data is not None:
            profile = verified_telegram_user(init_data, bot_token)
            if not profile:
                raise ApiError(401, "Откройте приложение заново через Telegram")
            uid = profile.pop("id")
            info = storage.get_user_info(uid)
            if not info.get("created_at") or any(info.get(k) != v for k, v in profile.items()):
                storage.register_user(uid, **profile)
        else:
            uid = storage.get_user_by_session(request.cookies.get(USER_COOKIE_NAME, ""))
        if uid is None:
            if guest_allowed:
                return None
            raise ApiError(401, "Войдите через Telegram или по коду из бота")
        if not storage.is_user_active(uid):
            raise ApiError(403, "Учётная запись заблокирована")
        return uid

    def check_origin(request):
        origins = request.headers.getall("Origin", [])
        if (len(origins) > 1 or request.headers.get("Sec-Fetch-Site") == "cross-site"
                or (not origins and (USER_COOKIE_NAME in request.cookies or ADMIN_COOKIE_NAME in request.cookies))):
            raise ApiError(403, "Запрос другого источника запрещён")
        if origins:
            try:
                own_origin = str(URL.build(scheme=request["scheme"], authority=request.host).origin())
            except ValueError:
                raise ApiError(400, "Некорректный адрес запроса")
            if origins[0] != own_origin:
                raise ApiError(403, "Запрос другого источника запрещён")

    def admin_binding(request):
        ua = request.headers.get("User-Agent", "")
        return (request["client_ip"], hashlib.sha256(ua.encode()).digest())

    def require_admin(request):
        token = request.cookies.get(ADMIN_COOKIE_NAME, "")
        session = admin_sessions.get(token)
        if session and session[0] <= time.monotonic():
            del admin_sessions[token]
            session = None
        if session is None or session[1] != admin_binding(request):
            raise ApiError(401, "Требуется вход администратора")

    @web.middleware
    async def security_middleware(request, handler):
        try:
            set_transport(request)
            if request.path.startswith("/api/"):
                route = request.match_info.route.name
                if not route:
                    raise ApiError(405 if request.match_info.http_exception and
                                   request.match_info.http_exception.status == 405 else 404, "Маршрут недоступен")
                if request.query_string:
                    raise ApiError(400, "Параметры в URL запрещены")
                ip = request["client_ip"]
                limits.check("api", ip, 240, 60)
                if request.method not in ("GET", "HEAD"):
                    limits.check("write", ip, 60, 60)
                    check_origin(request)
                if route in ("auth_code", "admin_login"):
                    attempts, window = (5, 900) if route == "admin_login" else (8, 600)
                    limits.check(route, ip, attempts, window)
                    limits.check(route, None, attempts * 12, window)
                if route.startswith("admin_") and route != "admin_login":
                    require_admin(request)
                elif route not in ("auth_code", "auth_logout", "admin_login"):
                    request["uid"] = get_user(request, guest_allowed=route == "state")
                request["body"] = await parse_body(request, route)
                # Recheck credentials after awaiting the request body and before a mutation.
                if request.method not in ("GET", "HEAD"):
                    if route.startswith("admin_") and route != "admin_login":
                        require_admin(request)
                    elif request.get("uid") is not None:
                        if get_user(request, guest_allowed=False) != request["uid"]:
                            raise ApiError(401, "Требуется повторный вход")
            response = await handler(request)
        except RadarLimitReached as error:
            response = web.json_response({"ok": False, "error": str(error)}, status=403)
        except ApiError as error:
            response = web.json_response({"ok": False, "error": str(error)}, status=error.status)
        except web.HTTPException as error:
            response = web.json_response({"ok": False, "error": error.reason}, status=error.status)
        admin_page = request.path in ("/admin", "/admin.html") or request.path.startswith("/api/admin/")
        ancestors = "'none'" if admin_page else "'self' https://web.telegram.org https://*.telegram.org"
        script_sources = "'self' https://telegram.org"
        media_policy = ""
        if handler == handle_landing:
            script_sources = f"'sha256-{LANDING_SCRIPT_HASH}'"
            media_policy = f"media-src {LANDING_VIDEO_URL}; "
        elif handler == handle_glass_landing:
            script_sources = "'self'"
            media_policy = f"media-src {GLASS_VIDEO_URL}; "
        response.headers.update({
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Content-Security-Policy": (
                "default-src 'self'; base-uri 'none'; object-src 'none'; form-action 'self'; "
                f"script-src {script_sources}; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com; img-src 'self' https://avito.st https://*.avito.st; "
                f"{media_policy}connect-src 'self'; frame-ancestors {ancestors}"
            ),
        })
        if request.get("scheme") == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if admin_page:
            response.headers["X-Frame-Options"] = "DENY"
        return response

    app = web.Application(middlewares=[security_middleware], client_max_size=16 * 1024)

    def session_response(request, name, token, ttl):
        response = web.json_response({"ok": True})
        response.set_cookie(name, token, max_age=ttl, path="/", httponly=True,
                            secure=request["scheme"] == "https", samesite="Strict")
        return response

    async def handle_auth_code(request):
        code = request["body"]["code"]
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
            raise ApiError(400, "Введите шестизначный код из бота")
        device_name = describe_user_agent(request.headers.get("User-Agent", ""))
        result = storage.verify_auth_code(code, device_name=device_name, ip=request["client_ip"])
        if not result:
            raise ApiError(401, "Код неверный или устарел")
        if result.get("error") == "device_limit":
            raise ApiError(
                403,
                f"Достигнут лимит подключений ({result['limit']} устройств на аккаунт). Отключите лишнее устройство в боте (/devices).",
            )
        if not storage.is_user_active(result["user_id"]):
            storage.revoke_session(result["token"])
            raise ApiError(403, "Учётная запись заблокирована")
        old = request.cookies.get(USER_COOKIE_NAME)
        if old:
            storage.revoke_session(old)
        return session_response(request, USER_COOKIE_NAME, result["token"], USER_COOKIE_TTL)

    async def handle_auth_logout(request):
        token = request.cookies.get(USER_COOKIE_NAME)
        if token:
            storage.revoke_session(token)
        return session_response(request, USER_COOKIE_NAME, "", 0)

    async def handle_state(request):
        uid = request["uid"]
        tasks, alerts, blocked = [], [], []
        devices_count = 0
        user = {"is_linked": False}
        plan = {"name": "free", **PLANS["free"]}
        if uid is not None:
            info = storage.get_user_info(uid)
            user = dict(select_fields(info, "user_id", "username", "first_name", "created_at", "balance"), is_linked=True)
            plan = info["plan"]
            tasks = [public_radar(t) for t in storage.get_user_tasks(uid)]
            alerts = [display_item(a) for a in storage.get_user_alerts(uid, limit=20)]
            blocked = storage.get_blocked_sellers(uid)
            devices = storage.list_user_devices(uid)
            devices_count = len(devices)
        else:
            devices = []
        return web.json_response({
            "ok": True, "user": user, "bot_username": bot_username, "poll_interval": poll_interval,
            "plan": plan, "plans": PLANS, "radars": tasks, "alerts": alerts, "blocked_sellers": blocked,
            "devices": devices, "devices_count": devices_count, "max_devices": MAX_DEVICES_PER_USER,
            "active_count": sum(1 for t in tasks if t.get("is_active", True)), "total_count": len(tasks),
        })

    async def handle_create_radar(request):
        uid, body = request["uid"], request["body"]
        name = require_text(body.get("name", "Новый радар"), 80)
        url = require_text(body["url"], 2048)
        if not valid_avito_url(url):
            raise ApiError(400, "Укажите корректную ссылку Avito")
        words = body.get("filter_words", [])
        if not isinstance(words, list) or len(words) > 30:
            raise ApiError(400, "Укажите не более 30 слов для фильтра")
        words = [require_text(word, 64) for word in words]
        mode = body.get("filter_mode", "exclude")
        if mode not in ("include", "exclude"):
            raise ApiError(400, "Некорректный режим фильтра")
        filter_shops = require_bool(body.get("filter_shops", False))
        ignore_vas = require_bool(body.get("ignore_vas", True))
        tid = storage.add_task(user_id=uid, chat_id=uid, name=name, url=url, filter_shops=filter_shops,
                               filter_words=words, filter_mode=mode, ignore_vas=ignore_vas)
        return web.json_response({"ok": True, "radar": public_radar(storage.get_task(tid, owner_id=uid))}, status=201)

    def owned_radar(request):
        task = storage.get_task(path_id(request, "task_id"), owner_id=request["uid"])
        if not task:
            raise ApiError(404, "Радар не найден")
        return task

    async def handle_toggle_radar(request):
        task = owned_radar(request)
        active = not task.get("is_active", True)
        storage.set_task_status(task["id"], active, owner_id=request["uid"])
        return web.json_response({"ok": True, "id": task["id"], "is_active": active})

    async def handle_delete_radar(request):
        tid = path_id(request, "task_id")
        if not storage.delete_task(tid, owner_id=request["uid"]):
            raise ApiError(404, "Радар не найден")
        return web.json_response({"ok": True, "id": tid})

    async def handle_test_radar(request):
        task = owned_radar(request)
        uid = request["uid"]
        if storage.get_user_plan(uid)["status"] == "expired":
            raise TrialExpired()
        if not valid_avito_url(task.get("url")):
            raise ApiError(400, "Сохранённая ссылка Avito недействительна")
        if brain is None:
            raise ApiError(503, "Парсер не подключён")
        limits.check("scan", uid, 3, 60)
        limits.check("scan_ip", request["client_ip"], 8, 60)
        if scan_slots.locked():
            raise ApiError(429, "Проверка занята. Повторите позже.")
        search_task = SearchTask(**select_fields(task, "id", "name", "url", "filter_shops", "filter_words",
                                                  "filter_mode", "ignore_vas"),
                                 blocked_sellers=storage.get_blocked_sellers(uid))
        async def scan():
            try:
                return await asyncio.to_thread(brain.parser.parse_url, search_task.url)
            finally:
                scan_slots.release()

        await scan_slots.acquire()
        try:
            items = await asyncio.shield(asyncio.create_task(scan()))
        except AvitoBlockException:
            raise ApiError(503, "Avito временно ограничил запросы. Повторите позже.")
        except Exception:
            logger.warning("Не удалось выполнить проверку радара")
            raise ApiError(502, "Не удалось выполнить проверку")
        if get_user(request, guest_allowed=False) != uid:
            raise ApiError(401, "Требуется повторный вход")
        if storage.get_user_plan(uid)["status"] == "expired":
            raise TrialExpired()
        matched = []
        for item in items:
            ok, _ = FilterEngine.matches_task(item, search_task)
            if ok:
                matched.append(display_item({
                    "title": item.title, "price_formatted": item.price_formatted,
                    "location": item.location or "Россия", "url": item.url,
                    "photo_url": item.main_image, "is_shop": bool(item.seller and item.seller.is_shop),
                }))
                if len(matched) >= 6:
                    break
        return web.json_response({"ok": True, "total_found": len(items), "matched_count": len(matched), "items": matched})

    async def handle_master_toggle(request):
        active = require_bool(request["body"]["active"])
        uid = request["uid"]
        updated = storage.set_all_task_status(uid, active)
        return web.json_response({"ok": True, "active": active, "updated": updated})

    async def handle_unblock_seller(request):
        uid = request["uid"]
        seller_id = require_text(request.match_info["seller_id"], 128)
        storage.unblock_seller(uid, seller_id)
        return web.json_response({"ok": True, "blocked_sellers": storage.get_blocked_sellers(uid)})

    async def handle_block_seller(request):
        uid = request["uid"]
        seller_id = require_text(request.match_info["seller_id"], 128)
        storage.block_seller(uid, seller_id)
        return web.json_response({"ok": True, "blocked_sellers": storage.get_blocked_sellers(uid)})

    async def handle_clear_blacklist(request):
        storage.clear_blacklist(request["uid"])
        return web.json_response({"ok": True, "blocked_sellers": []})

    async def handle_admin_login(request):
        credential = require_text(request["body"]["credential"], 512, strip=False)
        ip = request["client_ip"]
        if not await asyncio.to_thread(verify_password_hash, credential, admin_password_hash):
            storage.add_audit_log("ADMIN_LOGIN_FAIL", "", ip=ip)
            raise ApiError(401, "Неверный пароль")
        now = time.monotonic()
        for key in [key for key, sess in admin_sessions.items() if sess[0] <= now]:
            del admin_sessions[key]
        admin_sessions.pop(request.cookies.get(ADMIN_COOKIE_NAME, ""), None)
        sid = secrets.token_urlsafe(32)
        admin_sessions[sid] = (now + ADMIN_SESSION_TTL, admin_binding(request))
        storage.add_audit_log("ADMIN_LOGIN_OK", "", ip=ip)
        return session_response(request, ADMIN_COOKIE_NAME, sid, ADMIN_SESSION_TTL)

    async def handle_admin_logout(request):
        admin_sessions.pop(request.cookies.get(ADMIN_COOKIE_NAME, ""), None)
        return session_response(request, ADMIN_COOKIE_NAME, "", 0)

    async def handle_admin_overview(request):
        users = storage.get_all_users_summary()
        radars = storage.get_all_radars()
        return web.json_response({
            "ok": True,
            "plans": PLANS,
            "stats": {"users_total": len(users), "radars_total": len(radars),
                      "radars_active": sum(1 for r in radars if r.get("is_active", True)),
                      "alerts_total": sum(u["alerts_count"] for u in users),
                      "proxies_count": proxies_count, "poll_interval": poll_interval},
            "users": [select_fields(u, "user_id", "username", "first_name", "created_at", "plan", "balance", "is_active",
                                    "radars_active", "radars_total") for u in users],
            "radars": [dict(select_fields(r, "id", "user_id", "username", "name", "is_active"),
                            url=r["url"] if valid_avito_url(r.get("url")) else "") for r in radars],
            "promos": [public_promo(p) for p in storage.list_promos()],
            "audit_logs": [select_fields(a, "ts", "event", "detail", "ip") for a in storage.get_audit_logs(limit=40)],
        })

    def target_user(request):
        uid = path_id(request, "user_id")
        if not storage.user_exists(uid):
            raise ApiError(404, "Пользователь не найден")
        return uid

    async def handle_admin_set_plan(request):
        uid = target_user(request)
        plan = require_text(request["body"]["plan"], 16)
        if plan not in PLANS or not storage.set_user_plan(uid, plan):
            raise ApiError(400, "Неизвестный тариф")
        storage.add_audit_log("ADMIN_SET_PLAN", f"user={uid} -> {plan}", ip=request["client_ip"])
        return web.json_response({"ok": True, "user_id": uid, "plan": plan})

    async def handle_admin_balance(request):
        uid = target_user(request)
        amount = require_integer(request["body"]["amount"], -1000000, 1000000)
        new_balance = storage.add_balance(uid, amount)
        storage.add_audit_log("ADMIN_BALANCE", f"user={uid} delta={amount}", ip=request["client_ip"])
        return web.json_response({"ok": True, "user_id": uid, "balance": new_balance})

    async def handle_admin_toggle_user(request):
        uid = target_user(request)
        active = require_bool(request["body"]["is_active"])
        storage.set_user_active(uid, active)
        storage.add_audit_log("ADMIN_USER_STATUS", f"user={uid} active={active}", ip=request["client_ip"])
        return web.json_response({"ok": True, "user_id": uid, "is_active": active})

    async def handle_admin_delete_radar(request):
        tid = path_id(request, "task_id")
        if not storage.delete_task(tid):
            raise ApiError(404, "Радар не найден")
        storage.add_audit_log("ADMIN_DEL_RADAR", f"radar=#{tid}", ip=request["client_ip"])
        return web.json_response({"ok": True, "id": tid})

    async def handle_admin_create_promo(request):
        body = request["body"]
        code = promo_code(body["code"])
        kind = body["type"]
        uses = require_integer(body.get("max_uses", 10), 1, 10000)
        if kind == "balance":
            value = require_integer(body["value"], 1, 100000)
        elif kind == "plan" and body["value"] in ("pro", "team"):
            value = body["value"]
        else:
            raise ApiError(400, "Укажите сумму или тариф Pro / Team")
        try:
            promo = storage.create_promo(code, kind, value, uses)
        except ValueError:
            raise ApiError(409, "Промокод уже существует")
        storage.add_audit_log("ADMIN_CREATE_PROMO", code, ip=request["client_ip"])
        return web.json_response({"ok": True, "promo": public_promo(promo)}, status=201)

    async def handle_admin_delete_promo(request):
        code = promo_code(request.match_info["code"])
        if not storage.delete_promo(code):
            raise ApiError(404, "Промокод не найден")
        storage.add_audit_log("ADMIN_DEL_PROMO", code, ip=request["client_ip"])
        return web.json_response({"ok": True, "code": code})

    async def handle_admin_broadcast(request):
        body = request["body"]
        raw_text = body.get("text", "")
        if not isinstance(raw_text, str) or not raw_text.strip() or len(raw_text) > 2000:
            raise ApiError(400, "Укажите текст уведомления (до 2000 символов)")
        text = raw_text.strip()
        card_title = str(body.get("card_title") or "").strip()[:48]
        card_subtitle = str(body.get("card_subtitle") or "").strip()[:48]
        card_metric = str(body.get("card_metric") or "").strip()[:10]
        card_caption = str(body.get("card_caption") or "").strip()[:24]
        card_accent = "amber" if body.get("card_accent") == "amber" else "cyan"
        if not bot_token:
            raise ApiError(400, "BOT_TOKEN не настроен. Запустите сервер с токеном Telegram-бота.")
        from aiogram import Bot
        from aiogram.types import BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup

        menu_kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="🏠 Главное меню", callback_data="btn_main_menu")]]
        )
        card_bytes = (
            render_status_card(
                title=card_title or "YARSCOUT",
                subtitle=card_subtitle,
                metric=card_metric or "NEW",
                metric_caption=card_caption,
                accent=card_accent,
            )
            if (card_title or card_metric)
            else None
        )

        users = [u for u in storage.get_all_users_summary() if u.get("is_active", True) and int(u["user_id"]) > 0]
        sent = 0
        failed = 0
        async with Bot(token=bot_token).context() as tg_bot:
            for u in users:
                try:
                    if card_bytes:
                        await tg_bot.send_photo(
                            chat_id=int(u["user_id"]),
                            photo=BufferedInputFile(card_bytes, filename="yarscout-news.png"),
                            caption=text[:1024],
                            reply_markup=menu_kb,
                            parse_mode="HTML",
                        )
                    else:
                        await tg_bot.send_message(
                            chat_id=int(u["user_id"]),
                            text=text,
                            reply_markup=menu_kb,
                            parse_mode="HTML",
                        )
                    sent += 1
                except Exception:
                    failed += 1
        storage.add_audit_log("ADMIN_BROADCAST", f"sent={sent}, failed={failed}", ip=request["client_ip"])
        return web.json_response({"ok": True, "sent": sent, "failed": failed})

    async def handle_redeem_promo(request):
        uid = request["uid"]
        limits.check("promo", uid, 8, 60)
        limits.check("promo_ip", request["client_ip"], 16, 60)
        result = storage.redeem_promo(uid, promo_code(request["body"]["code"]))
        return web.json_response(select_fields(result, "ok", "message", "error", "promo"), status=200 if result["ok"] else 400)

    async def handle_subscription_autorenew(request):
        enabled = require_bool(request["body"]["enabled"])
        state = storage.set_auto_renew(request["uid"], enabled)
        return web.json_response({"ok": True, "auto_renew": state})

    async def handle_subscription_purchase(request):
        body = request["body"]
        plan = require_text(body["plan"], 16)
        months = body.get("months", 1)
        if months not in (1, 3, 6, 12):
            raise ApiError(400, "Допустимые сроки: 1, 3, 6 или 12 месяцев")
        result = storage.purchase_plan_from_balance(request["uid"], plan, months=months)
        return web.json_response(result, status=200 if result["ok"] else 400)

    async def handle_revoke_device(request):
        device_id = require_text(request.match_info["device_id"], 32)
        if not storage.revoke_device(request["uid"], device_id):
            raise ApiError(404, "Устройство не найдено")
        return web.json_response({"ok": True, "devices": storage.list_user_devices(request["uid"])})

    async def handle_admin_page(request):
        return web.FileResponse(WEBAPP_DIR / "admin.html")

    async def handle_index(request):
        return web.FileResponse(WEBAPP_DIR / "index.html")

    async def handle_landing(request):
        return web.FileResponse(WEBAPP_DIR / "landing" / "index.html")

    async def handle_glass_landing(request):
        return web.FileResponse(WEBAPP_DIR / "glass" / "index.html")

    app.add_routes([
        web.get("/api/state", handle_state, name="state"),
        web.post("/api/auth/code", handle_auth_code, name="auth_code"),
        web.post("/api/auth/logout", handle_auth_logout, name="auth_logout"),
        web.post("/api/promo/redeem", handle_redeem_promo, name="promo_redeem"),
        web.post("/api/subscription/autorenew", handle_subscription_autorenew, name="subscription_autorenew"),
        web.post("/api/subscription/purchase", handle_subscription_purchase, name="subscription_purchase"),
        web.delete("/api/devices/{device_id}", handle_revoke_device, name="device_delete"),
        web.post("/api/radars", handle_create_radar, name="radar_create"),
        web.post("/api/radars/{task_id}/toggle", handle_toggle_radar, name="radar_toggle"),
        web.post("/api/radars/{task_id}/test", handle_test_radar, name="radar_test"),
        web.delete("/api/radars/{task_id}", handle_delete_radar, name="radar_delete"),
        web.post("/api/radar/toggle", handle_master_toggle, name="radar_master"),
        web.post("/api/blacklist/{seller_id}", handle_block_seller, name="seller_block"),
        web.delete("/api/blacklist/{seller_id}", handle_unblock_seller, name="seller_delete"),
        web.delete("/api/blacklist", handle_clear_blacklist, name="blacklist_clear"),
        web.post("/api/admin/login", handle_admin_login, name="admin_login"),
        web.post("/api/admin/logout", handle_admin_logout, name="admin_logout"),
        web.get("/api/admin/overview", handle_admin_overview, name="admin_overview"),
        web.post("/api/admin/users/{user_id}/plan", handle_admin_set_plan, name="admin_plan"),
        web.post("/api/admin/users/{user_id}/balance", handle_admin_balance, name="admin_balance"),
        web.post("/api/admin/users/{user_id}/toggle", handle_admin_toggle_user, name="admin_toggle"),
        web.delete("/api/admin/radars/{task_id}", handle_admin_delete_radar, name="admin_delete_radar"),
        web.post("/api/admin/promos", handle_admin_create_promo, name="admin_create_promo"),
        web.delete("/api/admin/promos/{code}", handle_admin_delete_promo, name="admin_delete_promo"),
        web.post("/api/admin/broadcast", handle_admin_broadcast, name="admin_broadcast"),
        web.get("/admin", handle_admin_page),
        web.get("/landing", handle_landing),
        web.get("/landing/", handle_landing),
        web.get("/landing/index.html", handle_landing),
        web.get("/glass", handle_glass_landing),
        web.get("/glass/", handle_glass_landing),
        web.get("/glass/index.html", handle_glass_landing),
        web.get("/", handle_index),
    ])
    if WEBAPP_DIR.is_dir():
        app.router.add_static("/", WEBAPP_DIR, show_index=False)
    return app
