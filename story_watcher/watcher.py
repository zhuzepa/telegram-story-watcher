from telethon.errors import RPCError

from story_watcher.config import Settings
from story_watcher.database import StoryDatabase
from story_watcher.telegram_api import (
    StorySnapshot,
    ViewerSnapshot,
    create_authorized_client,
    get_pinned_stories,
    get_story_viewers,
)


async def check_stories_once(
    settings: Settings,
) -> list[tuple[StorySnapshot, ViewerSnapshot]]:
    """Один раз проверить сохранённые истории и вернуть новых зрителей."""

    client = await create_authorized_client(settings)

    try:
        stories = await get_pinned_stories(client)

        print(f"Найдено сохранённых историй: {len(stories)}")

        new_viewers: list[
            tuple[StorySnapshot, ViewerSnapshot]
        ] = []

        failed_stories = 0
        saved_viewers = 0

        with StoryDatabase(settings.database_path) as database:
            baseline_mode = not database.is_baseline_complete()

            if baseline_mode:
                print(
                    "Первый запуск: запоминаю существующих зрителей "
                    "без уведомлений."
                )

            for index, story in enumerate(stories, start=1):
                previous_views_count = (
                    database.get_story_views_count(story.story_id)
                )

                if not story.viewers_available:
                    database.save_story(
                        story_id=story.story_id,
                        story_date=story.date,
                        views_count=story.views_count,
                        viewers_available=False,
                    )
                    continue

                should_fetch_viewers = (
                    baseline_mode
                    or previous_views_count is None
                    or story.views_count != previous_views_count
                )

                if not should_fetch_viewers:
                    database.save_story(
                        story_id=story.story_id,
                        story_date=story.date,
                        views_count=story.views_count,
                        viewers_available=True,
                    )
                    continue

                print(
                    f"Проверяю историю {story.story_id} "
                    f"({index}/{len(stories)})..."
                )

                try:
                    viewers = await get_story_viewers(
                        client,
                        story.story_id,
                    )
                except RPCError as error:
                    failed_stories += 1
                    print(
                        f"История {story.story_id}: "
                        f"Telegram не дал прочитать зрителей "
                        f"({type(error).__name__})."
                    )
                    continue

                # Сначала сохраняем историю, потому что зрители
                # ссылаются на неё через внешний ключ SQLite.
                database.save_story(
                    story_id=story.story_id,
                    story_date=story.date,
                    views_count=story.views_count,
                    viewers_available=True,
                )

                for viewer in viewers:
                    is_new = database.add_viewer(
                        story_id=story.story_id,
                        viewer_id=viewer.viewer_id,
                        display_name=viewer.display_name,
                        username=viewer.username,
                        viewed_at=viewer.viewed_at,
                    )

                    if not is_new:
                        continue

                    saved_viewers += 1

                    if not baseline_mode:
                        new_viewers.append((story, viewer))

            if baseline_mode and failed_stories == 0:
                database.mark_baseline_complete()

        if baseline_mode:
            if failed_stories == 0:
                print(
                    f"Baseline завершён: сохранено зрителей — "
                    f"{saved_viewers}. Уведомления не отправлялись."
                )
            else:
                print(
                    "Baseline пока не завершён из-за ошибок Telegram. "
                    "Следующий запуск безопасно продолжит сбор."
                )
        else:
            print(f"Новых уникальных зрителей: {len(new_viewers)}")

            for story, viewer in new_viewers:
                account = (
                    f"@{viewer.username}"
                    if viewer.username
                    else f"ID {viewer.viewer_id}"
                )

                print(
                    f"История {story.story_id}: "
                    f"{viewer.display_name} ({account})"
                )

        return new_viewers

    finally:
        await client.disconnect()