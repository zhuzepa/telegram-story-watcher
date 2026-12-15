import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from story_watcher.database import StoryDatabase


class StoryDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        database_path = (
            Path(self.temporary_directory.name) / "test.sqlite3"
        )
        self.database = StoryDatabase(database_path)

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


if __name__ == "__main__":
    unittest.main()