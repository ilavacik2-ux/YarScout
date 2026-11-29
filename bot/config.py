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
            os.environ.setdefault(k.strip(), v.strip())

# Загружаем .env из корня rapira_engine
load_env_file(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
WEB_APP_URL: str = os.getenv("WEB_APP_URL", "https://rapiraparser.ru")
POLL_INTERVAL: int = int(os.getenv("POLL_INTERVAL", "8"))
DB_FILE: str = os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage.json")
