import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> str:
    """Текущее время UTC в формате ISO."""
    return datetime.now(timezone.utc).isoformat()


def datetime_to_text(value: datetime | None) -> str | None:
    """Преобразовать дату Telegram в строку для SQLite."""
    return value.isoformat() if value is not None else None


class StoryDatabase:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)

        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")

        self.create_tables()

    def create_tables(self) -> None:
        """Создать таблицы при первом запуске."""

        with self.connection:
            self.connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stories (
                    story_id INTEGER PRIMARY KEY,
                    story_date TEXT,
                    views_count INTEGER NOT NULL,
                    viewers_available INTEGER NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_checked_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS story_viewers (
                    story_id INTEGER NOT NULL,
                    viewer_id INTEGER NOT NULL,
                    display_name TEXT NOT NULL,
                    username TEXT,
                    viewed_at TEXT,
                    first_seen_at TEXT NOT NULL,

                    PRIMARY KEY (story_id, viewer_id),

                    FOREIGN KEY (story_id)
                        REFERENCES stories(story_id)
                        ON DELETE CASCADE
                );
                """
            )

    def is_baseline_complete(self) -> bool:
        """Были ли исходные просмотры уже запомнены."""

        row = self.connection.execute(
            """
            SELECT value
            FROM metadata
            WHERE key = 'baseline_complete'
            """
        ).fetchone()

        return row is not None and row["value"] == "1"

    def mark_baseline_complete(self) -> None:
        """Отметить успешное завершение первого сбора."""

        with self.connection:
            self.connection.execute(
                """
                INSERT INTO metadata (key, value)
                VALUES ('baseline_complete', '1')
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """
            )
    def get_story_views_count(self, story_id: int) -> int | None:
        """Получить сохранённое количество просмотров истории."""

        row = self.connection.execute(
            """
            SELECT views_count
            FROM stories
            WHERE story_id = ?
            """,
            (story_id,),
        ).fetchone()

        if row is None:
            return None

        return int(row["views_count"])

    def save_story(
        self,
        story_id: int,
        story_date: datetime | None,
        views_count: int,
        viewers_available: bool,
    ) -> None:
        """Добавить историю или обновить её состояние."""

        now = utc_now()

        with self.connection:
            self.connection.execute(
                """
                INSERT INTO stories (
                    story_id,
                    story_date,
                    views_count,
                    viewers_available,
                    first_seen_at,
                    last_checked_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(story_id) DO UPDATE SET
                    story_date = excluded.story_date,
                    views_count = excluded.views_count,
                    viewers_available = excluded.viewers_available,
                    last_checked_at = excluded.last_checked_at
                """,
                (
                    story_id,
                    datetime_to_text(story_date),
                    views_count,
                    int(viewers_available),
                    now,
                    now,
                ),
            )

    def add_viewer(
        self,
        story_id: int,
        viewer_id: int,
        display_name: str,
        username: str | None,
        viewed_at: datetime | None,
    ) -> bool:
        """
        Сохранить зрителя.

        Возвращает True только для новой пары история + зритель.
        """

        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT OR IGNORE INTO story_viewers (
                    story_id,
                    viewer_id,
                    display_name,
                    username,
                    viewed_at,
                    first_seen_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    story_id,
                    viewer_id,
                    display_name,
                    username,
                    datetime_to_text(viewed_at),
                    utc_now(),
                ),
            )

            is_new = cursor.rowcount == 1

            if not is_new:
                self.connection.execute(
                    """
                    UPDATE story_viewers
                    SET
                        display_name = ?,
                        username = ?,
                        viewed_at = ?
                    WHERE story_id = ? AND viewer_id = ?
                    """,
                    (
                        display_name,
                        username,
                        datetime_to_text(viewed_at),
                        story_id,
                        viewer_id,
                    ),
                )

        return is_new

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "StoryDatabase":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

