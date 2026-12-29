import json
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from story_watcher.database import StoryDatabase


class NotificationError(RuntimeError):
    """Бот не подтвердил отправку."""


def send_pending_notifications(
    database_path: Path, token: str, chat_id: int
) -> int:
    with StoryDatabase(database_path) as database, database.connection:
        database.connection.execute("BEGIN IMMEDIATE")
        rows = database.get_pending_notifications()

        if not rows:
            return 0

        lines = ["<b>Новые зрители историй</b>"]
        for row in rows:
            lines.append("")
            date_text = row["story_date"]

            if date_text:
                published = datetime.fromisoformat(date_text).astimezone()
                lines.append(f"<b>История от {published:%d.%m.%Y в %H:%M}</b>")
            else:
                lines.append(f"<b>История №{row['story_id']}</b>")

            caption = " ".join((row["story_caption"] or "").split())
            if caption:
                lines.append(f"«{escape(caption[:80])}»")

            name = " ".join(row["display_name"].split())[:64]
            username = row["username"]
            account = f" (@{escape(username[:32])})" if username else ""
            lines.append(f"Зритель: {escape(name)}{account}")

            viewed_at = datetime.fromisoformat(row["viewed_at"]).astimezone()
            lines.append(f"Время просмотра: {viewed_at:%d.%m.%Y в %H:%M}")

            if row["story_url"]:
                url = escape(row["story_url"], quote=True)
                lines.append(f'<a href="{url}">Открыть историю</a>')

        try:
            request = Request(
                f"https://api.telegram.org/bot{token}/sendMessage",
                data=urlencode(
                    {
                        "chat_id": chat_id,
                        "text": "\n".join(lines),
                        "parse_mode": "HTML",
                        "link_preview_options": json.dumps({"is_disabled": True}),
                    }
                ).encode(),
                method="POST",
            )
            with urlopen(request, timeout=15) as response:
                result = json.load(response)
        except HTTPError as error:
            raise NotificationError(
                f"Telegram Bot API вернул HTTP {error.code}."
            ) from None
        except (OSError, ValueError):
            raise NotificationError(
                "Не удалось получить подтверждение от Telegram."
            ) from None

        if not isinstance(result, dict) or result.get("ok") is not True:
            raise NotificationError("Telegram не подтвердил отправку.")

        database.mark_notifications_sent(rows)

    return len(rows)
