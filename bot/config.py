"""
Конфигурация Telegram-бота Rapira.
"""
import os
from typing import Optional

def load_env_file(filepath: str = ".env"):
    if not os.path.exists(filepath):
        return
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            value = v.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in {chr(34), chr(39)}:
                value = value[1:-1]
            os.environ.setdefault(k.strip(), value)

# Загружаем .env из корня rapira_engine
load_env_file(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
WEB_APP_URL: str = os.getenv("WEB_APP_URL", "https://rapiraparser.ru")
POLL_INTERVAL: int = int(os.getenv("POLL_INTERVAL", "15"))
TASK_DELAY: float = float(os.getenv("TASK_DELAY", "1.5"))
WEBAPP_PORT: int = int(os.getenv("WEBAPP_PORT", "5055"))
ADMIN_PASSWORD_HASH: str = os.getenv("ADMIN_PASSWORD_HASH", "")
WEBAPP_HOST: str = os.getenv("WEBAPP_HOST", "127.0.0.1")
TRUSTED_PROXY_IP: str = os.getenv("TRUSTED_PROXY_IP", "")
FORCE_HTTPS: bool = os.getenv("FORCE_HTTPS", "0") == "1"
if WEBAPP_HOST not in {"127.0.0.1", "::1", "localhost"} and not FORCE_HTTPS:
    raise RuntimeError("Внешний интерфейс требует FORCE_HTTPS=1 и HTTPS-прокси.")
DB_FILE: str = os.getenv("DB_FILE") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage.json")
