"""Bot javoblarini haqiqiy Telegram'siz (tokensiz) tekshirish."""
import shutil
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from telegram import Update

from bot import main

OWNER_ID = 111
FRIEND_ID = 222
STRANGER_ID = 999


def make_message(video=None, document=None):
    msg = MagicMock()
    msg.video = video
    msg.document = document
    msg.reply_text = AsyncMock()
    msg.reply_video = AsyncMock()
    return msg


def make_media(size, source=None):
    tg_file = MagicMock()

    async def download_to_drive(custom_path):
        shutil.copy(source, custom_path)

    tg_file.download_to_drive = AsyncMock(side_effect=download_to_drive)
    media = MagicMock()
    media.file_size = size
    media.get_file = AsyncMock(return_value=tg_file)
    return media


def replies(msg):
    return [c.args[0] for c in msg.reply_text.call_args_list]


async def test_start_greets_in_uzbek():
    msg = make_message()
    await main.start(SimpleNamespace(message=msg), None)
    text = replies(msg)[0]
    assert "Assalomu alaykum" in text
    assert "video yuboring" in text


async def test_video_is_received_described_and_sent_back(sample_video):
    media = make_media(sample_video.stat().st_size, sample_video)
    msg = make_message(video=media)

    await main.handle_video(SimpleNamespace(message=msg), None)

    texts = replies(msg)
    assert texts[0].startswith("Videongizni oldim")
    assert "Davomiyligi: 3 soniya" in texts[1]
    assert "Hajmi:" in texts[1]
    msg.reply_video.assert_awaited_once()


async def test_video_sent_as_file_is_accepted(sample_video):
    media = make_media(sample_video.stat().st_size, sample_video)
    media.mime_type = "video/mp4"
    msg = make_message(document=media)

    await main.handle_video(SimpleNamespace(message=msg), None)

    assert replies(msg)[0].startswith("Videongizni oldim")
    msg.reply_video.assert_awaited_once()


async def test_too_big_video_is_explained_and_not_downloaded():
    media = make_media(25 * 1024 * 1024)
    msg = make_message(video=media)

    await main.handle_video(SimpleNamespace(message=msg), None)

    text = replies(msg)[0]
    assert "juda katta" in text
    assert "20 MB" in text
    media.get_file.assert_not_called()
    msg.reply_video.assert_not_called()


async def test_broken_video_gives_friendly_error(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"bu video emas")
    msg = make_message(video=make_media(bad.stat().st_size, bad))

    await main.handle_video(SimpleNamespace(message=msg), None)

    assert replies(msg)[-1] == main.ERROR_TEXT
    msg.reply_video.assert_not_called()


# --- Faqat egasiga javob berish ---

def make_update(user_id, text=None, with_video=False):
    data = {
        "update_id": 1,
        "message": {
            "message_id": 1,
            "date": int(datetime.now(timezone.utc).timestamp()),
            "chat": {"id": user_id, "type": "private"},
            "from": {"id": user_id, "is_bot": False, "first_name": "Test"},
        },
    }
    if text:
        data["message"]["text"] = text
        data["message"]["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text)}]
    if with_video:
        data["message"]["video"] = {
            "file_id": "f", "file_unique_id": "u",
            "width": 1, "height": 1, "duration": 1,
        }
    return Update.de_json(data, None)


def handlers_that_accept(app, update):
    # Har bir handler'ning filtrini tekshiramiz (Telegram serveriga murojaat qilmasdan).
    return [h for h in app.handlers[0] if h.filters.check_update(update)]


def test_only_allowed_people_get_answers():
    # Soxta token: tarmoqqa ulanmaydi, faqat filtrlar tekshiriladi.
    app = main.build_application("123456:FAKE-TOKEN-FOR-TESTS", (OWNER_ID, FRIEND_ID))

    for user_id in (OWNER_ID, FRIEND_ID):
        assert handlers_that_accept(app, make_update(user_id, text="/start"))
        assert handlers_that_accept(app, make_update(user_id, with_video=True))

    assert not handlers_that_accept(app, make_update(STRANGER_ID, text="/start"))
    assert not handlers_that_accept(app, make_update(STRANGER_ID, with_video=True))
