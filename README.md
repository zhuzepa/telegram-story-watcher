# Telegram Story Watcher

Учебный проект для macOS. Программа проверяет сохранённые в твоём профиле истории Telegram и сообщает о новых зрителях через отдельного бота. В уведомлении видны дата публикации, время просмотра, подпись и ссылка на историю, если они доступны.

Telethon читает истории через твой личный аккаунт. SQLite хранит историю наблюдений, а бот отправляет уведомления в твой личный чат.

## Установка на macOS

Нужен Python 3.11 или новее. Открой терминал в папке проекта и выполни:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

Если `.venv` и `.env` уже настроены, используй их.

## Настройка Telegram

1. На [my.telegram.org/apps](https://my.telegram.org/apps) возьми `api_id` и `api_hash` своего Telegram-приложения. Если приложение уже создано, подойдут его данные. Впиши их в `TELEGRAM_API_ID` и `TELEGRAM_API_HASH` в локальном `.env`.
2. В официальном [@BotFather](https://t.me/BotFather) создай отдельного бота командой `/newbot`. Впиши токен в `TELEGRAM_BOT_TOKEN` в локальном `.env`.
3. Открой личный чат с ботом и нажми **Start** с того же аккаунта, чьи истории будешь отслеживать.
4. Узнай ID своего аккаунта командой ниже и впиши выведенное число в `TELEGRAM_BOT_CHAT_ID`.

```bash
python - <<'PY'
import asyncio

from story_watcher.config import load_settings
from story_watcher.telegram_api import create_authorized_client


async def show_chat_id():
    client = await create_authorized_client(load_settings())
    try:
        account = await client.get_me()
        print(f"TELEGRAM_BOT_CHAT_ID={account.id}")
    finally:
        await client.disconnect()


asyncio.run(show_chat_id())
PY
```

При первом входе отсканируй QR-код через **Telegram → Настройки → Устройства → Подключить устройство**. Если Telegram попросит пароль двухэтапной защиты, введи его локально в терминале.

Файл `.env`, сессия Telegram и база SQLite хранятся локально и игнорируются Git. Держи токен, API hash и QR входа у себя. Для публикации используй пустой шаблон `.env.example`.

## Запуск

```bash
python main.py          # Одна проверка
python main.py --watch  # Сразу, затем с заданным интервалом
```

По умолчанию `POLL_INTERVAL_SECONDS=3600`, то есть один час между проверками. Чтобы остановить программу, нажми **Ctrl+C**. Проверки идут, пока программа запущена и Mac бодрствует. После перезагрузки запусти команду снова.

## Как считаются новые просмотры

- Первый успешный сбор сохраняет доступных зрителей без уведомлений.
- Один зритель учитывается один раз для каждой истории. В очередь попадают впервые обнаруженные просмотры с известным временем, если на момент обнаружения им не больше суток.
- Telegram может ограничивать доступ к спискам зрителей. Скрытые через Stealth Mode просмотры и повторные просмотры отдельно не отслеживаются. [Ограничения Telegram Stories](https://core.telegram.org/api/stories)

## Тесты

```bash
python -m unittest discover -s tests -v
```