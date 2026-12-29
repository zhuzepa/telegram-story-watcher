import argparse
import asyncio
import logging
import time

from story_watcher.config import ConfigError, load_settings
from story_watcher.notifier import NotificationError, send_pending_notifications
from story_watcher.watcher import check_stories_once


def main() -> None:
    parser = argparse.ArgumentParser(description="Telegram Story Watcher")
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Повторять проверку с интервалом из .env",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logger = logging.getLogger(__name__)

    try:
        settings = load_settings(require_bot=True)
        token = settings.bot_token
        chat_id = settings.bot_chat_id

        if not token:
            raise ConfigError("Укажи TELEGRAM_BOT_TOKEN в локальном .env.")
        if chat_id is None or chat_id <= 0:
            raise ConfigError("Укажи TELEGRAM_BOT_CHAT_ID в локальном .env.")

        while True:
            try:
                asyncio.run(check_stories_once(settings))
                sent = send_pending_notifications(
                    settings.database_path, token, chat_id
                )
                logger.info("Отправлено записей о новых зрителях: %s", sent)
            except (NotificationError, OSError) as error:
                message = (
                    f"{error} Очередь сохранена."
                    if isinstance(error, NotificationError)
                    else f"Сбой проверки: {type(error).__name__}."
                )
                if not args.watch:
                    raise SystemExit(message) from None
                logger.warning("%s", message)

            if not args.watch:
                return

            interval = settings.poll_interval_seconds
            logger.info("Следующая проверка через %s сек.", interval)
            time.sleep(interval)
    except ConfigError as error:
        raise SystemExit(str(error)) from None
    except KeyboardInterrupt:
        logger.info("Story Watcher остановлен.")


if __name__ == "__main__":
    main()