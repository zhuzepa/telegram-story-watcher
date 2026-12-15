import asyncio

from story_watcher.config import load_settings
from story_watcher.watcher import check_stories_once


def main() -> None:
    settings = load_settings()
    asyncio.run(check_stories_once(settings))


if __name__ == "__main__":
    main()