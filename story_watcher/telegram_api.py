import asyncio
from dataclasses import dataclass
from datetime import datetime
from getpass import getpass

import qrcode
from telethon import TelegramClient, functions, types
from telethon.errors import (
    PasswordHashInvalidError,
    SessionPasswordNeededError,
)

from story_watcher.config import Settings


@dataclass(frozen=True, slots=True)
class StorySnapshot:
    story_id: int
    date: datetime | None
    views_count: int
    viewers_available: bool
    caption: str | None = None
    url: str | None = None


@dataclass(frozen=True, slots=True)
class ViewerSnapshot:
    viewer_id: int
    display_name: str
    username: str | None
    viewed_at: datetime | None


async def authorize_with_qr(client: TelegramClient) -> None:
    """Авторизовать личный аккаунт через локальный QR-код."""

    await client.connect()

    if await client.is_user_authorized():
        return

    qr_login = await client.qr_login()

    qr = qrcode.QRCode(border=1)
    qr.add_data(qr_login.url)
    qr.make(fit=True)
    qr.print_ascii(invert=True)

    print(
        "Открой Telegram на телефоне: "
        "Настройки → Устройства → Подключить устройство."
    )

    try:
        await qr_login.wait()
    except SessionPasswordNeededError:
        password = getpass("Введите локально пароль 2FA: ")

        try:
            await client.sign_in(password=password)
        except PasswordHashInvalidError as error:
            raise RuntimeError(
                "Telegram отклонил пароль двухэтапной защиты."
            ) from error

    except asyncio.TimeoutError as error:
        raise RuntimeError(
            "QR-код истёк. Запустите программу ещё раз."
        ) from error


async def create_authorized_client(
    settings: Settings,
) -> TelegramClient:
    """Создать авторизованный клиент личного аккаунта."""

    settings.session_path.parent.mkdir(parents=True, exist_ok=True)

    client = TelegramClient(
        str(settings.session_path),
        settings.api_id,
        settings.api_hash,
    )

    try:
        await authorize_with_qr(client)

        user = await client.get_me()

        if user is None or getattr(user, "bot", False):
            raise RuntimeError(
                "Нужно войти через личный аккаунт, а не через бота."
            )

        return client

    except Exception:
        await client.disconnect()
        raise


async def get_pinned_stories(
    client: TelegramClient,
    owner_username: str | None = None,
) -> list[StorySnapshot]:
    """Получить сохранённые в профиле истории."""

    stories: list[StorySnapshot] = []
    known_story_ids: set[int] = set()

    offset_id = 0
    page_limit = 100

    while True:
        result = await client(
            functions.stories.GetPinnedStoriesRequest(
                peer=types.InputPeerSelf(),
                offset_id=offset_id,
                limit=page_limit,
            )
        )

        page = result.stories

        if not page:
            break

        page_story_ids: list[int] = []
        added_on_page = 0

        for item in page:
            story_id = getattr(item, "id", None)

            if not isinstance(story_id, int):
                continue

            page_story_ids.append(story_id)

            if story_id in known_story_ids:
                continue

            known_story_ids.add(story_id)
            added_on_page += 1

            views = getattr(item, "views", None)
            story_url = None
            if (
                owner_username
                and getattr(item, "public", False)
                and not getattr(item, "noforwards", False)
            ):
                story_url = f"https://t.me/{owner_username}/s/{story_id}"

            stories.append(
                StorySnapshot(
                    story_id=story_id,
                    date=getattr(item, "date", None),
                    views_count=int(getattr(views, "views_count", 0) or 0),
                    viewers_available=bool(getattr(views, "has_viewers", False)),
                    caption=getattr(item, "caption", None),
                    url=story_url,
                )
            )

        if (
            len(page) < page_limit
            or not page_story_ids
            or added_on_page == 0
        ):
            break

        next_offset_id = page_story_ids[-1]

        if next_offset_id == offset_id:
            break

        offset_id = next_offset_id

    return stories


def get_display_name(user: object | None) -> tuple[str, str | None]:
    """Получить безопасное отображаемое имя пользователя."""

    if user is None:
        return "Неизвестный пользователь", None

    first_name = getattr(user, "first_name", None)
    last_name = getattr(user, "last_name", None)
    username = getattr(user, "username", None) or None

    name_parts = [
        part
        for part in (first_name, last_name)
        if isinstance(part, str) and part
    ]

    display_name = " ".join(name_parts)

    if not display_name and username:
        display_name = f"@{username}"

    if not display_name:
        display_name = "Неизвестный пользователь"

    return display_name, username


async def get_story_viewers(
    client: TelegramClient,
    story_id: int,
) -> list[ViewerSnapshot]:
    """Получить доступных Telegram зрителей одной истории."""

    viewers: list[ViewerSnapshot] = []
    known_viewer_ids: set[int] = set()

    offset = ""
    page_limit = 100

    while True:
        result = await client(
            functions.stories.GetStoryViewsListRequest(
                peer=types.InputPeerSelf(),
                id=story_id,
                offset=offset,
                limit=page_limit,
            )
        )

        users_by_id = {
            user.id: user
            for user in result.users
            if isinstance(getattr(user, "id", None), int)
        }

        for view in result.views:
            viewer_id = getattr(view, "user_id", None)

            # Публичные пересылки и репосты не являются обычными зрителями.
            if not isinstance(viewer_id, int):
                continue

            if viewer_id in known_viewer_ids:
                continue

            known_viewer_ids.add(viewer_id)

            display_name, username = get_display_name(
                users_by_id.get(viewer_id)
            )

            viewers.append(
                ViewerSnapshot(
                    viewer_id=viewer_id,
                    display_name=display_name,
                    username=username,
                    viewed_at=getattr(view, "date", None),
                )
            )

        next_offset = getattr(result, "next_offset", None)

        if not next_offset or next_offset == offset:
            break

        offset = next_offset

    return viewers
