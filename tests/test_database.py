import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from story_watcher.database import StoryDatabase


class StoryDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name) / "test.sqlite3"
        )
        self.database = StoryDatabase(self.database_path)

    def tearDown(self) -> None:
        self.database.close()
        self.temporary_directory.cleanup()

    def test_baseline_status(self) -> None:
        self.assertFalse(self.database.is_baseline_complete())

        self.database.mark_baseline_complete()

        self.assertTrue(self.database.is_baseline_complete())

    def test_same_viewer_is_new_only_once(self) -> None:
        story_date = datetime.now(timezone.utc)

        self.database.save_story(
            story_id=293,
            story_date=story_date,
            views_count=107,
            viewers_available=True,
        )

        first_result = self.database.add_viewer(
            story_id=293,
            viewer_id=123456789,
            display_name="Тестовый зритель",
            username="test_viewer",
            viewed_at=story_date,
        )

        second_result = self.database.add_viewer(
            story_id=293,
            viewer_id=123456789,
            display_name="Тестовый зритель",
            username="test_viewer",
            viewed_at=story_date,
        )

        self.assertTrue(first_result)
        self.assertFalse(second_result)

    def test_only_recent_views_go_in_queue_after_baseline(self) -> None:
        now = datetime.now(timezone.utc)
        self.database.save_story(293, now - timedelta(days=7), 12, True)
        self.database.add_viewer(293, 1, "Baseline", None, now)
        self.database.mark_baseline_complete()

        old_view = now - timedelta(days=7)
        self.assertTrue(self.database.add_viewer(293, 2, "Old", None, old_view))
        self.database.add_viewer(293, 3, "Unknown date", None, None)
        recent_view = now - timedelta(hours=2)
        self.assertTrue(self.database.add_viewer(293, 4, "Recent", None, recent_view))
        self.assertFalse(self.database.add_viewer(293, 4, "Recent", None, recent_view))

        queued = self.database.connection.execute(
            "SELECT viewer_id FROM pending_notifications"
        ).fetchall()
        self.assertEqual([row["viewer_id"] for row in queued], [4])

    def test_migration_skips_legacy_backlog_and_preserves_retry(self) -> None:
        now = datetime.now(timezone.utc)
        self.database.save_story(293, now - timedelta(days=7), 12, True)
        self.database.mark_baseline_complete()
        connection = self.database.connection
        connection.executescript(
            """
            DROP TRIGGER queue_recent_viewer;
            CREATE TRIGGER queue_new_viewer AFTER INSERT ON story_viewers
            BEGIN
                INSERT INTO pending_notifications (story_id, viewer_id)
                VALUES (NEW.story_id, NEW.viewer_id);
            END;
            """
        )
        self.database.add_viewer(293, 1, "Old", None, now - timedelta(days=7))
        self.database.add_viewer(293, 2, "Unknown", None, None)
        self.database.add_viewer(293, 3, "Recent", None, now - timedelta(hours=1))
        # A previous send can fail. Freshness is measured at discovery.
        with connection:
            connection.execute(
                """
                UPDATE story_viewers SET viewed_at = ?, first_seen_at = ?
                WHERE viewer_id = 3
                """,
                ((now - timedelta(days=3, hours=1)).isoformat(),
                 (now - timedelta(days=3)).isoformat()),
            )

        with StoryDatabase(self.database_path) as reopened:
            rows = reopened.get_pending_notifications()
            self.assertEqual([row["viewer_id"] for row in rows], [3])
            self.assertTrue(reopened.is_baseline_complete())
            self.assertFalse(
                reopened.add_viewer(293, 1, "Old", None, now - timedelta(days=7))
            )
            reopened.add_viewer(293, 4, "Old too", None, now - timedelta(days=2))
            self.assertEqual(
                reopened.connection.execute(
                    "SELECT COUNT(*) FROM pending_notifications"
                ).fetchone()[0],
                3,
            )


if __name__ == "__main__":
    unittest.main()
