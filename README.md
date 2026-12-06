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

### Локальный сайт и админка

Требуется Python 3.12. Из корня проекта выполните:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m bot.admin_secret
./start_webapp.sh
```

Сайт доступен по адресу http://127.0.0.1:5055, админка — по пути /admin. Единственный токен хранится в ~/.config/yarscout/admin-token.txt. Замена — через модуль bot.admin_secret с флагом --rotate и перезапуск. Запуск ./start_bot.sh включает также Telegram и мониторинг при настроенном BOT_TOKEN. Пользователь получает код входа в личном чате бота. Администратор создаёт промокоды на баланс или тариф и задаёт число активаций. Пользователь вводит код в профиле. Тариф по коду действует до следующей смены тарифа.

### Развёртывание на сервере

На VPS понадобятся Docker Engine с плагином Compose, Python 3 и каталог проекта. Закрепите публичный IPv4 за VPS и создайте для домена запись A с этим адресом. Публикуйте AAAA только при рабочем IPv6. Разрешите входящие TCP 80 и 443 в сетевом экране VPS и у провайдера. Caddy получает и продлевает сертификат автоматически. PostgreSQL и приложение доступны внутри сетей Compose. [Условия выпуска сертификата Caddy](https://caddyserver.com/docs/automatic-https#overview)

**Подготовка исходников и токена.** Перенесите на VPS чистую копию исходников с шаблоном `.env.example`. Исключите из передачи `.git/`, прежний `.env`, `proxies.txt`, `bot/storage.json*` и `.venv/`. Прежний токен Telegram попал в историю Git. До запуска на VPS отзовите его в личном чате с @BotFather командой `/revoke`, выберите бота и получите новый токен. Укажите его в `BOT_TOKEN` нового серверного `.env` через редактор из следующего шага.

**Первый запуск.** Из корня проекта в приватном каталоге сервера выполните команды ниже. Скрипт создаёт новый `.env` с правами владельца и случайными ключами. Если файл уже есть, команда остановится на его создании. В последней команде укажите свой редактор при необходимости.

```sh
umask 077
python3 - <<'PYSETUP'
import base64, secrets
from pathlib import Path

values = {
    "POSTGRES_PASSWORD": secrets.token_hex(32),
    "YARSCOUT_DB_PASSWORD": secrets.token_hex(32),
    "STORAGE_ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
}
template = Path(".env.example").read_text().splitlines()
with Path(".env").open("x") as target:
    for line in template:
        key = line.partition("=")[0]
        print(f"{key}={values[key]}" if key in values else line, file=target)
PYSETUP
python3 -m bot.admin_secret
vi .env
```

Укажите в `PUBLIC_DOMAIN` имя домена без схемы и пути. Пустой `BOT_TOKEN` запускает только веб-приложение. Для переноса существующего зашифрованного хранилища установите исходный `STORAGE_ENCRYPTION_KEY` **до** миграции и первого старта приложения. Локальный ключ по умолчанию хранится в `~/.config/yarscout/storage.key`. Сохраните резервную копию ключа отдельно от базы. Вход в админку использует токен из `~/.config/yarscout/admin-token.txt`. Для проверки DNS задайте в оболочке `domain` равным значению `PUBLIC_DOMAIN`.

```sh
domain=app.example.org  # замените на свой домен
getent ahostsv4 "$domain"
docker compose config --quiet
docker compose up -d --wait db
```

**Перенос данных, если нужен.** Остановите запись в старое хранилище, сделайте защищённую копию файла и импортируйте её в пустую базу. Передача через stdin позволяет читать исходный файл с правами владельца без изменения прав. Повторный запуск с тем же содержимым распознаётся как уже выполненный импорт.

```sh
docker compose run --build --rm -T yarscout sh -ec 'umask 077; cat > /tmp/source.json; python -m bot.migrate_storage /tmp/source.json' < bot/storage.json
```

**Запуск и проверка снаружи.**

```sh
docker compose up -d --build
docker compose ps
curl -sSI "http://$domain/"
curl -fsS "https://$domain/api/state" | python3 -c 'import json,sys; assert json.load(sys.stdin)["ok"]'
curl -sS -o /dev/null -w '%{http_code}\n' "https://$domain/admin"
curl -sS -o /dev/null -w '%{http_code}\n' "https://$domain/api/admin/overview"
```

Ожидаемые результаты по порядку — редирект на HTTPS, успешная проверка гостевого API, затем HTTP 200 и 401. Откройте `https://<ваш-домен>/admin` и проверьте вход. При ошибке запуска смотрите `docker compose logs --tail=80 db yarscout https`.

**Проверка перед открытием доступа.** На VPS откройте Mini App кнопкой бота с отдельного Telegram-аккаунта. Убедитесь, что начислились 48 часов и два радара, а повторный вход не меняет срок. Создайте радар по названию и городу. Команда `/notifytest` в личном чате бота проверяет Telegram отдельно от Avito. Кнопка «Проверить» возле радара проверяет выдачу. Подтвердите, что настоящее новое совпадение попало в ленту и в личный чат. После окончания пробного срока радары остаются в аккаунте, но фоновые проверки приостанавливаются. Подтвердите возобновление на тестовом аккаунте с тарифным промокодом.

При ответе Avito 403/429 интерфейс показывает ограничение источника, а воркер делает паузу. Наличие публичного IPv4 само по себе не подтверждает работоспособность поиска. Если источник недоступен, отложите платный запуск до проверки допустимого способа доступа к данным. Оплата в Mini App пока не подключена. Перед продажами нужны Telegram Stars, выдача оплаченного срока после проверки платежа, обработка повторной доставки события об оплате и проверка возврата.

**Обновление и откат приложения.** В каталоге работающего релиза до обновления сохраните его образ и резервную копию БД. Дамп содержит зашифрованные записи и требует соответствующего ключа. Каталог с копиями должен находиться вне репозитория.

```sh
umask 077
mkdir -p "$HOME/yarscout-backups"
dump="$HOME/yarscout-backups/before-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose exec -T db pg_dump -U postgres -d yarscout -Fc > "$dump" &&
  docker compose exec -T db pg_restore --list < "$dump" > /dev/null
docker image tag "$(docker compose images -q yarscout)" yarscout-local:rollback
```

После успешной проверки архива установите новый релиз в тот же каталог, сохраните приватный `.env`, выполните запуск и проверки выше. При ошибке версии приложения со старой совместимой схемой верните предыдущий образ следующей командой из того же каталога. Тома PostgreSQL и Caddy сохраняются.

```sh
docker compose -f docker-compose.yml -f - up -d --no-deps --no-build --pull never yarscout <<'YAML'
services:
  yarscout:
    image: yarscout-local:rollback
YAML
```

Повторите внешние проверки. Перед следующим обычным запуском Compose верните файлы рабочего релиза. При первой неудачной установке `docker compose down` остановит сервисы и сохранит тома. Схема и роли из `docker-entrypoint-initdb.d` создаются на пустом томе. Изменения схемы для существующей базы требуют отдельной миграции и плана восстановления.

### Проверка

```sh
.venv/bin/python -m unittest discover
.venv/bin/python test_brain.py
pip-audit -r requirements.txt
```
