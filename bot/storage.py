"""
Хранилище данных бота (Storage).
Сохраняет задачи, настройки пользователей и черный список продавцов в JSON-файл.
"""
import json
import os
import time
from typing import Dict, Any, List, Optional
from core.models import SearchTask

class BotStorage:
    def __init__(self, filepath: str):
        self.filepath = filepath
        self.data: Dict[str, Any] = {
            "users": {},
            "tasks": {},
            "blocked_sellers": {},  # user_id -> [seller_ids]
            "last_task_id": 0
        }
        self.load()

    def load(self):
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
            except Exception:
                pass

    def save(self):
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Ошибка сохранения storage: {e}")

    def register_user(self, user_id: int, username: Optional[str] = None):
        uid = str(user_id)
        if uid not in self.data["users"]:
            self.data["users"][uid] = {
                "user_id": user_id,
                "username": username,
                "created_at": time.time(),
                "is_active": True
            }
            self.save()

    def add_task(
        self,
        user_id: int,
        chat_id: int,
        name: str,
        url: str,
        filter_shops: bool = False,
        filter_words: Optional[List[str]] = None,
        filter_mode: str = "exclude",
        ignore_vas: bool = True
    ) -> int:
        self.data["last_task_id"] += 1
        task_id = self.data["last_task_id"]
        tid = str(task_id)

        self.data["tasks"][tid] = {
            "id": task_id,
            "user_id": user_id,
            "chat_id": chat_id,
            "name": name,
            "url": url,
            "filter_shops": filter_shops,
            "filter_words": filter_words or [],
            "filter_mode": filter_mode,
            "ignore_vas": ignore_vas,
            "is_active": True,
            "created_at": time.time()
        }
        self.save()
        return task_id

    def get_user_tasks(self, user_id: int) -> List[Dict[str, Any]]:
        uid = user_id
        return [t for t in self.data["tasks"].values() if t.get("user_id") == uid]

    def get_task(self, task_id: int) -> Optional[Dict[str, Any]]:
        return self.data["tasks"].get(str(task_id))

    def set_task_status(self, task_id: int, is_active: bool) -> bool:
        tid = str(task_id)
        if tid in self.data["tasks"]:
            self.data["tasks"][tid]["is_active"] = is_active
            self.save()
            return True
        return False

    def delete_task(self, task_id: int) -> bool:
        tid = str(task_id)
        if tid in self.data["tasks"]:
            del self.data["tasks"][tid]
            self.save()
            return True
        return False

    def block_seller(self, user_id: int, seller_id: str) -> None:
        uid = str(user_id)
        if uid not in self.data["blocked_sellers"]:
            self.data["blocked_sellers"][uid] = []
        if seller_id not in self.data["blocked_sellers"][uid]:
            self.data["blocked_sellers"][uid].append(seller_id)
            self.save()

    def get_blocked_sellers(self, user_id: int) -> List[str]:
        return self.data["blocked_sellers"].get(str(user_id), [])

    def get_all_active_search_tasks(self) -> List[SearchTask]:
        """Преобразует активные задачи из хранилища в SearchTask для RapiraBrain"""
        tasks: List[SearchTask] = []
        for t in self.data["tasks"].values():
            if not t.get("is_active", True):
                continue
            uid = t.get("user_id", 0)
            blocked = self.get_blocked_sellers(uid)
            task = SearchTask(
                id=t["id"],
                name=t.get("name", f"Поиск #{t['id']}"),
                url=t["url"],
                filter_shops=t.get("filter_shops", False),
                filter_words=t.get("filter_words", []),
                filter_mode=t.get("filter_mode", "exclude"),
                ignore_vas=t.get("ignore_vas", True),
                blocked_sellers=blocked
            )
            tasks.append(task)
        return tasks
