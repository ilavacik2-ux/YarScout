"""Transactional storage shared by the Telegram bot, web API, and worker."""
import math
import os
import re
import secrets
import time
from typing import Any, Dict

from core.models import SearchTask
from .storage_backend import FileBackend, StorageCipher

PLANS: Dict[str, Dict[str, Any]] = {
    "free": {"max_radars": 2, "label": "Пробный", "speed_sec": 15, "price": 0},
    "pro": {"max_radars": 15, "label": "Pro", "speed_sec": 5, "price": 1490},
    "team": {"max_radars": 50, "label": "Team", "speed_sec": 3, "price": 3490},
}

SESSION_TTL = 24 * 3600
MAX_DEVICES_PER_USER = 5
TRIAL_DURATION = 48 * 3600
LEGACY_TRIAL_DURATION = 72 * 3600


def registration_time(user):
    value = user.get("created_at")
    if type(value) in (float, int) and 0 < value < 253402300800 and math.isfinite(value):
        return value
    return None


def plan_info(user, now=None):
    name = user.get("plan", "free")
    name = name if name in PLANS else "free"
    started = registration_time(user)
    ends = started + user.get("trial_duration", LEGACY_TRIAL_DURATION) if started is not None else None
    now = time.time() if now is None else now
    paid_until = user.get("plan_expires_at")
    if type(paid_until) not in (int, float) or not math.isfinite(paid_until):
        paid_until = None

    info = {
        "name": name,
        **PLANS[name],
        "trial_ends_at": ends,
        "plan_expires_at": paid_until,
        "expires_at": ends if name == "free" else paid_until,
        "days_left": None,
        "auto_renew": bool(user.get("auto_renew", False)),
        "status": "paid",
    }
    if name == "free":
        if started is not None and started <= now < ends:
            info["status"] = "trial"
            info["days_left"] = max(1, math.ceil((ends - now) / 86400))
        else:
            info.update(status="expired", max_radars=0, days_left=0)
    elif paid_until is not None:
        if now < paid_until:
            info["days_left"] = max(1, math.ceil((paid_until - now) / 86400))
        else:
            info.update(status="expired", max_radars=0, days_left=0)
    return info


def registered(tx, user_id, username=None, first_name=None):
    user = tx.get("users", user_id)
    if user is None:
        user = {"user_id": user_id, "username": username, "first_name": first_name, "plan": "free", "balance": 0,
                "created_at": time.time(), "trial_duration": TRIAL_DURATION, "is_active": True}
        tx.put("users", user_id, user)
    else:
        updates = {k: v for k, v in (("username", username), ("first_name", first_name))
                   if v is not None and user.get(k) != v}
        if updates:
            user.update(updates)
            tx.put("users", user_id, user)
    return user


def promo_value(kind, value):
    if kind == "balance" and type(value) is int and 1 <= value <= 100000:
        return value
    if kind == "plan" and value in PLANS:
        return value
    raise ValueError("Некорректное вознаграждение промокода")


class RadarLimitReached(ValueError):
    """The account already has its maximum number of radars."""


class TrialExpired(RadarLimitReached):
    def __init__(self):
        super().__init__("Пробный период завершён. Для работы радаров нужен платный тариф.")


def radar_limit(user):
    if not user.get("is_active", True):
        raise RadarLimitReached("Учётная запись заблокирована")
    plan = plan_info(user)
    if plan["status"] == "expired":
        raise TrialExpired()
    return plan["max_radars"]


def effective_tasks(tasks, users):
    # Keep configured searches on expiry or downgrade so upgrading can restore them.
    now = time.time()
    remaining = {u["user_id"]: plan_info(u, now)["max_radars"] for u in users if u.get("is_active", True)}
    for task in sorted(tasks, key=lambda t: t["id"]):
        uid = task["user_id"]
        active = task.get("is_active", True) and remaining.get(uid, 0) > 0
        if active:
            remaining[uid] -= 1
        yield {**task, "is_active": active}


def owner_tasks(tx, user_id):
    user = tx.get("users", user_id)
    return list(effective_tasks(tx.values("tasks", owner=user_id), [user] if user else []))


class BotStorage:
    def __init__(self, filepath):
        db_url = os.environ.get("DATABASE_URL")
        self.cipher = StorageCipher(database=bool(db_url))
        if db_url:
            from .storage_postgres import PostgresBackend
            self.backend = PostgresBackend(db_url, self.cipher)
        else:
            self.backend = FileBackend(filepath, self.cipher)

    def register_user(self, user_id, username=None, first_name=None):
        with self.backend.transaction(user_id, write=True) as tx:
            registered(tx, user_id, username, first_name)

    def user_exists(self, user_id):
        with self.backend.transaction(user_id) as tx:
            return tx.get("users", user_id) is not None

    def is_user_active(self, user_id):
        with self.backend.transaction(user_id) as tx:
            user = tx.get("users", user_id)
            return bool(user and user.get("is_active", True))

    def get_user_info(self, user_id):
        with self.backend.transaction(user_id) as tx:
            user = tx.get("users", user_id) or {}
            return {"user_id": user_id, "username": user.get("username"), "first_name": user.get("first_name"),
                    "balance": user.get("balance", 0), "plan": plan_info(user),
                    "created_at": registration_time(user)}

    def add_balance(self, user_id, amount):
        with self.backend.transaction(user_id, write=True) as tx:
            user = registered(tx, user_id)
            user["balance"] = max(0, int(user.get("balance", 0)) + amount)
            tx.put("users", user_id, user)
            return user["balance"]

    def _create_code(self, tx, group, user_id, ttl):
        now = time.time()
        tx.purge_expired(group, now)
        tx.remove_for_owner(group, user_id)
        while True:
            code = (str(secrets.randbelow(900000) + 100000) if group == "auth_codes"
                    else secrets.token_hex(4).upper())
            index = self.cipher.index(group, code)
            if tx.get(group, index) is None:
                tx.put(group, index, {"user_id": user_id, "expires_at": now + ttl})
                return code

    def create_auth_code(self, user_id, username=None, first_name=None):
        with self.backend.transaction(write=True) as tx:
            registered(tx, user_id, username, first_name)
            return self._create_code(tx, "auth_codes", user_id, 600)

    def _consume_code(self, tx, group, code):
        index = self.cipher.index(group, code)
        entry = tx.get(group, index)
        if entry:
            tx.remove(group, index)
            if entry["expires_at"] > time.time():
                return int(entry["user_id"])
        return None

    def verify_auth_code(self, code, *, device_name="Браузер", ip=""):
        with self.backend.transaction(write=True) as tx:
            uid = self._consume_code(tx, "auth_codes", code.strip())
            if uid is None:
                return None
            user = tx.get("users", uid)
            if not user or not user.get("is_active", True):
                return None
            now = time.time()
            tx.purge_expired("sessions", now)
            active = [s for s in tx.values("sessions", owner=uid) if s.get("expires_at", 0) > now]
            if len(active) >= MAX_DEVICES_PER_USER:
                return {
                    "error": "device_limit",
                    "limit": MAX_DEVICES_PER_USER,
                    "active_count": len(active),
                }
            token = secrets.token_urlsafe(32)
            token_index = self.cipher.index("sessions", token)
            device_id = secrets.token_hex(4)
            tx.put("sessions", token_index, {
                "user_id": uid,
                "token_index": token_index,
                "device_id": device_id,
                "device_name": str(device_name or "Веб-устройство")[:48],
                "ip": str(ip or "")[:45],
                "created_at": now,
                "expires_at": now + SESSION_TTL,
            })
            return {"token": token, "user_id": uid, "device_id": device_id}

    def get_user_by_session(self, token):
        if not token:
            return None
        with self.backend.transaction() as tx:
            entry = tx.get("sessions", self.cipher.index("sessions", token))
            if entry and entry["expires_at"] > time.time():
                user = tx.get("users", entry["user_id"])
                if user and user.get("is_active", True):
                    return int(entry["user_id"])
        return None

    def revoke_session(self, token):
        with self.backend.transaction(write=True) as tx:
            return tx.remove("sessions", self.cipher.index("sessions", token))

    def list_user_devices(self, user_id):
        now = time.time()
        with self.backend.transaction(user_id) as tx:
            devices = [
                {
                    "device_id": s.get("device_id", ""),
                    "device_name": s.get("device_name", "Веб-устройство"),
                    "ip": s.get("ip", ""),
                    "created_at": s.get("created_at", 0),
                    "expires_at": s.get("expires_at", 0),
                }
                for s in tx.values("sessions", owner=user_id)
                if s.get("expires_at", 0) > now
            ]
            return sorted(devices, key=lambda d: d.get("created_at", 0), reverse=True)

    def revoke_device(self, user_id, device_id):
        with self.backend.transaction(user_id, write=True) as tx:
            for s in tx.values("sessions", owner=user_id):
                if s.get("device_id") == device_id and s.get("token_index"):
                    return tx.remove("sessions", s["token_index"])
            return False

    def revoke_all_devices(self, user_id):
        with self.backend.transaction(user_id, write=True) as tx:
            active = tx.values("sessions", owner=user_id)
            count = len(active)
            tx.remove_for_owner("sessions", user_id)
            return count

    def claim_notice(self, user_id, notice_key):
        with self.backend.transaction(user_id, write=True) as tx:
            user = tx.get("users", user_id)
            if not user or not user.get("is_active", True):
                return False
            notices = list(user.get("notices") or [])
            if notice_key in notices:
                return False
            user["notices"] = [*notices, notice_key]
            tx.put("users", user_id, user)
            return True

    def create_admin_code(self, user_id):
        with self.backend.transaction(write=True) as tx:
            return self._create_code(tx, "admin_codes", user_id, 300)

    def verify_admin_code(self, code):
        with self.backend.transaction(write=True) as tx:
            return self._consume_code(tx, "admin_codes", code.strip().upper())

    def get_single_registered_user_id(self):
        with self.backend.transaction() as tx:
            ids = [int(u["user_id"]) for u in tx.values("users") if int(u["user_id"]) > 0]
            return ids[0] if len(ids) == 1 else None

    def get_user_plan(self, user_id):
        return self.get_user_info(user_id)["plan"]

    def set_user_plan(self, user_id, plan, days=30):
        if plan not in PLANS:
            return False
        with self.backend.transaction(user_id, write=True) as tx:
            user = registered(tx, user_id)
            now = time.time()
            if plan == "free":
                user["plan"] = "free"
                user["plan_expires_at"] = None
            else:
                base = now
                if user.get("plan") == plan and type(user.get("plan_expires_at")) in (int, float):
                    base = max(now, user["plan_expires_at"])
                user["plan"] = plan
                user["plan_expires_at"] = base + int(days) * 86400
            tx.put("users", user_id, user)
        return True

    def purchase_plan_from_balance(self, user_id, plan, months=1):
        if plan not in ("pro", "team"):
            return {"ok": False, "error": "Выберите платный тариф Pro или Team"}
        discounts = {1: 0, 3: 5, 6: 10, 12: 15}
        days_map = {1: 30, 3: 90, 6: 180, 12: 365}
        if months not in discounts:
            months = 1
        base_price = int(PLANS[plan]["price"]) * months
        price = round(base_price * (100 - discounts[months]) / 100)
        days = days_map[months]
        with self.backend.transaction(user_id, write=True) as tx:
            user = registered(tx, user_id)
            if not user.get("is_active", True):
                return {"ok": False, "error": "Учётная запись заблокирована"}
            balance = int(user.get("balance", 0))
            if balance < price:
                return {"ok": False, "error": f"Недостаточно средств. Нужно {price} ₽, на балансе {balance} ₽."}
            now = time.time()
            base_time = now
            if user.get("plan") == plan and type(user.get("plan_expires_at")) in (int, float):
                base_time = max(now, user["plan_expires_at"])
            user["balance"] = balance - price
            user["plan"] = plan
            user["plan_expires_at"] = base_time + days * 86400
            tx.put("users", user_id, user)
            return {
                "ok": True,
                "plan": plan_info(user, now),
                "balance": user["balance"],
                "days_added": days,
                "price_paid": price,
            }

    def set_auto_renew(self, user_id, enabled):
        with self.backend.transaction(user_id, write=True) as tx:
            user = registered(tx, user_id)
            user["auto_renew"] = bool(enabled)
            tx.put("users", user_id, user)
            return user["auto_renew"]

    def can_add_radar(self, user_id):
        with self.backend.transaction(user_id) as tx:
            user = tx.get("users", user_id) or {}
            return user.get("is_active", True) and len(tx.values("tasks")) < plan_info(user)["max_radars"]

    def add_task(self, user_id, chat_id, name, url, filter_shops=False, filter_words=None,
                 filter_mode="exclude", ignore_vas=True):
        with self.backend.transaction(user_id, write=True) as tx:
            user = registered(tx, user_id)
            if len(tx.values("tasks")) >= radar_limit(user):
                raise RadarLimitReached("Достигнут лимит радаров для вашего тарифа")
            task_id = tx.next_task_id()
            tx.put("tasks", task_id, {"id": task_id, "user_id": user_id, "chat_id": chat_id,
                                      "name": name, "url": url, "filter_shops": filter_shops,
                                      "filter_words": filter_words or [], "filter_mode": filter_mode,
                                      "ignore_vas": ignore_vas, "is_active": True, "created_at": time.time()})
            return task_id

    def get_user_tasks(self, user_id):
        with self.backend.transaction(user_id) as tx:
            return owner_tasks(tx, user_id)

    def get_task(self, task_id, *, owner_id=None):
        with self.backend.transaction(owner_id) as tx:
            task = tx.get("tasks", task_id)
            if task:
                return next(t for t in owner_tasks(tx, task["user_id"]) if t["id"] == task["id"])

    def record_scan_result(self, user_id, task_id, status):
        with self.backend.transaction(user_id, write=True) as tx:
            task = tx.get("tasks", task_id)
            if task is None or task["user_id"] != user_id:
                return
            now = time.time()
            if task.get("scan_status") == status and now - task.get("checked_at", 0) < 60:
                return
            task.update(scan_status=status, checked_at=now)
            tx.put("tasks", task_id, task)

    def set_task_status(self, task_id, is_active, *, owner_id=None):
        with self.backend.transaction(owner_id, write=True) as tx:
            task = tx.get("tasks", task_id)
            if not task:
                return False
            if is_active:
                uid = task["user_id"]
                limit = radar_limit(tx.get("users", uid) or {})
                enabled = [t["id"] for t in owner_tasks(tx, uid) if t["is_active"]]
                if task["id"] not in enabled and len(enabled) >= limit:
                    raise RadarLimitReached("Достигнут лимит радаров для вашего тарифа")
            task["is_active"] = is_active
            tx.put("tasks", task_id, task)
            return True

    def set_all_task_status(self, user_id, is_active):
        with self.backend.transaction(user_id, write=True) as tx:
            tasks = tx.values("tasks")
            if is_active and len(tasks) > radar_limit(tx.get("users", user_id) or {}):
                raise RadarLimitReached("Достигнут лимит радаров для вашего тарифа")
            for task in tasks:
                task["is_active"] = is_active
                tx.put("tasks", task["id"], task)
            return len(tasks)

    def delete_task(self, task_id, *, owner_id=None):
        with self.backend.transaction(owner_id, write=True) as tx:
            return tx.remove("tasks", task_id)

    def block_seller(self, user_id, seller_id):
        with self.backend.transaction(user_id, write=True) as tx:
            sellers = tx.get("blocked_sellers", user_id) or []
            if seller_id not in sellers:
                tx.put("blocked_sellers", user_id, [*sellers, seller_id])

    def get_blocked_sellers(self, user_id):
        with self.backend.transaction(user_id) as tx:
            return tx.get("blocked_sellers", user_id) or []

    def unblock_seller(self, user_id, seller_id):
        with self.backend.transaction(user_id, write=True) as tx:
            sellers = tx.get("blocked_sellers", user_id) or []
            if seller_id not in sellers:
                return False
            sellers.remove(seller_id)
            tx.put("blocked_sellers", user_id, sellers)
            return True

    def clear_blacklist(self, user_id):
        with self.backend.transaction(user_id, write=True) as tx:
            tx.remove("blocked_sellers", user_id)

    def add_alert(self, user_id, alert_data, *, require_active=False):
        with self.backend.transaction(user_id, write=True) as tx:
            if require_active:
                if not any(t["id"] == alert_data["task_id"] and t["is_active"] for t in owner_tasks(tx, user_id)):
                    return False
            entries = tx.get("alerts", user_id) or []
            tx.put("alerts", user_id, [alert_data, *entries[:29]])
            return True

    def get_user_alerts(self, user_id, limit=20):
        with self.backend.transaction(user_id) as tx:
            return (tx.get("alerts", user_id) or [])[:limit]

    def add_audit_log(self, event, detail="", ip=""):
        with self.backend.transaction(write=True) as tx:
            entries = tx.get("audit_logs", "all") or []
            tx.put("audit_logs", "all", [{"ts": time.time(), "event": event, "detail": detail, "ip": ip},
                                         *entries[:99]])

    def get_audit_logs(self, limit=40):
        with self.backend.transaction() as tx:
            return (tx.get("audit_logs", "all") or [])[:limit]

    def set_user_active(self, user_id, is_active):
        with self.backend.transaction(user_id, write=True) as tx:
            user = tx.get("users", user_id)
            if not user:
                return False
            user["is_active"] = bool(is_active)
            tx.put("users", user_id, user)
            if not is_active:
                for group in ("sessions", "auth_codes", "admin_codes"):
                    tx.remove_for_owner(group, user_id)
            return True

    def get_all_users_summary(self):
        with self.backend.transaction() as tx:
            accounts = tx.values("users")
            radars = {}
            for task in effective_tasks(tx.values("tasks"), accounts):
                counts = radars.setdefault(task["user_id"], [0, 0])
                counts[0] += 1
                counts[1] += bool(task.get("is_active", True))
            users = []
            for user in accounts:
                uid = user["user_id"]
                total, active = radars.get(uid, (0, 0))
                users.append({"user_id": uid, "username": user.get("username"), "first_name": user.get("first_name"),
                              "plan": plan_info(user),
                              "balance": user.get("balance", 0), "is_active": user.get("is_active", True),
                              "created_at": registration_time(user), "radars_total": total,
                              "radars_active": active, "alerts_count": len(tx.get("alerts", uid) or [])})
            return sorted(users, key=lambda u: u.get("created_at") or 0, reverse=True)

    def get_all_radars(self):
        with self.backend.transaction() as tx:
            users = tx.values("users")
            names = {u["user_id"]: u.get("username") for u in users}
            tasks = [{**t, "username": names.get(t["user_id"])} for t in effective_tasks(tx.values("tasks"), users)]
            return sorted(tasks, key=lambda t: t.get("created_at") or 0, reverse=True)

    def create_promo(self, code, promo_type, value, max_uses=10):
        code = code.strip().upper()
        if not re.fullmatch(r"[A-Z0-9_-]{3,24}", code) or type(max_uses) is not int or not 1 <= max_uses <= 10000:
            raise ValueError("Некорректный код или лимит активаций")
        promo = {"code": code, "type": promo_type, "value": promo_value(promo_type, value),
                 "max_uses": max_uses, "used_by": [], "created_at": time.time()}
        with self.backend.transaction(write=True) as tx:
            if tx.get("promocodes", code) is not None:
                raise ValueError("Промокод уже существует")
            tx.put("promocodes", code, promo)
        return promo

    def delete_promo(self, code):
        with self.backend.transaction(write=True) as tx:
            return tx.remove("promocodes", code.strip().upper())

    def list_promos(self):
        with self.backend.transaction() as tx:
            return sorted(tx.values("promocodes"), key=lambda p: p.get("created_at") or 0, reverse=True)

    def redeem_promo(self, user_id, code):
        code = code.strip().upper()
        with self.backend.transaction(user_id, write=True, promo=code) as tx:
            promo = tx.get("promocodes", code)
            if not promo:
                return {"ok": False, "error": "Промокод не найден"}
            used_by = [int(uid) for uid in promo.get("used_by", [])]
            if user_id in used_by:
                return {"ok": False, "error": "Вы уже активировали этот промокод"}
            if len(used_by) >= promo.get("max_uses", 1):
                return {"ok": False, "error": "Лимит активаций промокода исчерпан"}
            try:
                value = promo_value(promo["type"], promo["value"])
            except (KeyError, ValueError, TypeError):
                return {"ok": False, "error": "Некорректное вознаграждение промокода"}
            user = registered(tx, user_id)
            if not user.get("is_active", True):
                return {"ok": False, "error": "Аккаунт заблокирован"}
            if promo["type"] == "balance":
                user["balance"] = int(user.get("balance", 0)) + value
                msg = f"Начислено +{value} ₽ на баланс"
            else:
                now = time.time()
                base = now
                if user.get("plan") == value and type(user.get("plan_expires_at")) in (int, float):
                    base = max(now, user["plan_expires_at"])
                user["plan"] = value
                user["plan_expires_at"] = base + 30 * 86400
                msg = f"Активирован тариф {PLANS[value]['label']} на 30 дней"
            promo["used_by"] = [*used_by, user_id]
            tx.put("users", user_id, user)
            tx.put("promocodes", code, promo)
            return {"ok": True, "message": msg, "promo": code}

    def get_all_active_search_tasks(self):
        with self.backend.transaction() as tx:
            tasks = []
            for t in effective_tasks(tx.values("tasks"), tx.values("users")):
                if not t["is_active"]:
                    continue
                tasks.append(SearchTask(id=t["id"], name=t.get("name", f"Поиск #{t['id']}"), url=t["url"],
                                        filter_shops=t.get("filter_shops", False), filter_words=t.get("filter_words", []),
                                        filter_mode=t.get("filter_mode", "exclude"), ignore_vas=t.get("ignore_vas", True),
                                        blocked_sellers=tx.get("blocked_sellers", t["user_id"]) or []))
            return sorted(tasks, key=lambda t: t.id)
