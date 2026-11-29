# 🦅 YarScout — Avito Sniper & Real-time Radar System

Автономный высокоскоростной мониторинг и перехват новых объявлений с Avito в реальном времени быстрее обычных покупателей и перекупщиков.

---

## 📁 Структура проекта

* `webapp/` — WebApp / Telegram Mini App (интерфейс в стиле Obsidian Chrome Arcs & Miracle dot-matrix):
  * `index.html` — главное SPA приложение (радары, live-лента, конструктор поиска, пресеты в 1 клик, тарифы, профиль).
  * `assets/` — 3D-логотипы, видео-превью, текстуры.
* `bot/` — Telegram-бот на aiogram 3:
  * `main.py` — точка входа для бота.
  * `handlers.py` — команды, диалоги создания поисков, добавление в черный список.
  * `worker.py` — фоновый воркер опроса выдачи.
  * `storage.py` — сохранение задач и настроек пользователей.
* `core/` — Ядро парсера и фильтрации:
  * `avito_parser.py` — парсинг страниц и SSR JSON с обходом WAF через Chrome TLS fingerprint (curl_cffi).
  * `proxy_manager.py` — ротация резидентных RU-прокси и обработка 429/403.
  * `filter_engine.py` — фильтрация минус-слов, отсечение магазинов, проверка цен.
  * `deduplicator.py` — защита от повторных уведомлений.
* `run_live.py` — автономный запуск циклического мониторинга в терминале.
* `test_brain.py` — тестирование ядра и фильтрации на тестовых данных.
* `.env` — файл конфигурации (токен бота, порт, прокси).

---

## 🚀 Быстрый запуск

### 1. Запуск WebApp (Telegram Mini App)
```bash
./start_webapp.sh
# или
python3 -m http.server 5055 --directory webapp
```
Откройте в браузере: **http://localhost:5055**

### 2. Запуск Telegram-бота
Убедитесь, что в файле `.env` указан `BOT_TOKEN`:
```bash
./start_bot.sh
# или
python3 -m bot.main
```

### 3. Автономный мониторинг в терминале
```bash
python3 run_live.py
```
