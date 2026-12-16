"""Bot javoblarini haqiqiy Telegram'siz (tokensiz) tekshirish."""
import shutil
from pathlib import Path
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from telegram import Update

from bot import main, video
from bot.config import Config

OWNER_ID = 111
FRIEND_ID = 222
STRANGER_ID = 999
FAKE_TOKEN = "123456:FAKE-TOKEN-FOR-TESTS"


@pytest.fixture
def cloud_context(tmp_path):
    cfg = Config(token=FAKE_TOKEN, allowed_user_ids=(OWNER_ID,), work_dir=str(tmp_path / "work"))
    return SimpleNamespace(bot_data={"config": cfg})


@pytest.fixture
def local_context(tmp_path):
    cfg = Config(
        token=FAKE_TOKEN,
        allowed_user_ids=(OWNER_ID,),
        api_url="http://bridge:8081",
        work_dir=str(tmp_path / "work"),
    )
    return SimpleNamespace(bot_data={"config": cfg})


def make_message(video=None, document=None):
    msg = MagicMock()
    msg.video = video
    msg.document = document
    msg.reply_text = AsyncMock()
    msg.reply_video = AsyncMock()
    return msg


def make_media(size, source=None, file_path="videos/file_1.mp4"):
    tg_file = MagicMock()
    tg_file.file_path = file_path

    async def download_to_drive(custom_path, **kwargs):
        shutil.copy(source, custom_path)

    tg_file.download_to_drive = AsyncMock(side_effect=download_to_drive)
    media = MagicMock()
    media.file_size = size
    media.get_file = AsyncMock(return_value=tg_file)
    return media


def replies(msg):
    return [c.args[0] for c in msg.reply_text.call_args_list]


async def test_start_greets_in_uzbek(cloud_context):
    msg = make_message()
    await main.start(SimpleNamespace(message=msg), cloud_context)
    text = replies(msg)[0]
    assert "Assalomu alaykum" in text
    assert "video yuboring" in text
    assert "jim joylarni kesib" in text


def sent_video(msg):
    """Bot yuborgan video: (fayl yo'li, izoh)."""
    kwargs = msg.reply_video.call_args.kwargs
    return kwargs["video"], kwargs["caption"]


async def test_silence_is_cut_and_sent_back(gap_video, cloud_context):
    media = make_media(gap_video.stat().st_size, gap_video)
    msg = make_message(video=media)
    seen = {}

    async def remember(**kwargs):
        # Vaqtinchalik papka o'chirilishidan oldin faylni tekshiramiz
        seen["duration"] = video.get_duration(kwargs["video"])

    msg.reply_video.side_effect = remember

    await main.handle_video(SimpleNamespace(message=msg), cloud_context)

    texts = replies(msg)
    assert texts[0].startswith("Videongizni oldim")
    assert "Davomiyligi: 6 soniya" in texts[1]
    assert texts[2] == main.CUTTING_TEXT
    path, caption = sent_video(msg)
    assert path.name == "jimliksiz.mp4"
    assert caption == "✂️ Jimlik kesildi: 6 soniya → 4 soniya (2 soniya qisqardi)"
    assert seen["duration"] == pytest.approx(4.3, abs=0.15)
    # Vaqtinchalik papka tozalangan bo'lishi kerak
    assert list(Path(cloud_context.bot_data["config"].work_dir).iterdir()) == []


async def test_video_without_silence(sample_video, cloud_context):
    msg = make_message(video=make_media(sample_video.stat().st_size, sample_video))

    await main.handle_video(SimpleNamespace(message=msg), cloud_context)

    assert replies(msg)[-1] == main.NO_SILENCE_TEXT
    msg.reply_video.assert_not_called()


async def test_video_without_audio(silent_video, cloud_context):
    msg = make_message(video=make_media(silent_video.stat().st_size, silent_video))

    await main.handle_video(SimpleNamespace(message=msg), cloud_context)

    assert replies(msg)[-1] == main.NO_AUDIO_TEXT
    msg.reply_video.assert_not_called()


async def test_cut_failure_gives_friendly_error(gap_video, cloud_context, monkeypatch):
    def broken(*args):
        raise video.VideoError("buzildi")

    monkeypatch.setattr(main.video, "cut_silences", broken)
    msg = make_message(video=make_media(gap_video.stat().st_size, gap_video))

    await main.handle_video(SimpleNamespace(message=msg), cloud_context)

    assert replies(msg)[-1] == main.CUT_ERROR_TEXT
    msg.reply_video.assert_not_called()


async def test_video_sent_as_file_is_accepted(gap_video, cloud_context):
    media = make_media(gap_video.stat().st_size, gap_video)
    media.mime_type = "video/mp4"
    msg = make_message(document=media)

    await main.handle_video(SimpleNamespace(message=msg), cloud_context)

    assert replies(msg)[0].startswith("Videongizni oldim")
    msg.reply_video.assert_awaited_once()


async def test_over_20mb_is_refused_without_bridge(cloud_context):
    media = make_media(25 * 1024 * 1024)
    msg = make_message(video=media)

    await main.handle_video(SimpleNamespace(message=msg), cloud_context)

    text = replies(msg)[0]
    assert "juda katta" in text
    assert "20.0 MB" in text
    media.get_file.assert_not_called()
    msg.reply_video.assert_not_called()


async def test_big_video_is_cut_with_bridge(gap_video, local_context, tmp_path):
    # Ko'prik videoni o'z papkasiga yuklab qo'ygan deb faraz qilamiz.
    server_file = tmp_path / "server" / FAKE_TOKEN / "videos" / "file_7.mp4"
    server_file.parent.mkdir(parents=True)
    shutil.copy(gap_video, server_file)
    media = make_media(500 * 1024 * 1024, file_path=str(server_file))
    msg = make_message(video=media)

    await main.handle_video(SimpleNamespace(message=msg), local_context)

    texts = replies(msg)
    assert texts[0].startswith("Videongizni oldim")
    assert "Davomiyligi: 6 soniya" in texts[1]
    # Nusxa olinmaydi, ko'prikdagi fayl to'g'ridan-to'g'ri ishlatiladi
    media.get_file.return_value.download_to_drive.assert_not_called()
    path, _ = sent_video(msg)
    # Natija ko'prik ham ko'ra oladigan umumiy papkada yaratiladi
    assert Path(local_context.bot_data["config"].work_dir) in path.parents
    # Ishlatib bo'lingach, disk to'lmasligi uchun o'chiriladi
    assert not server_file.exists()


async def test_3gb_video_is_accepted_with_bridge(local_context):
    media = make_media(3 * 1024 * 1024 * 1024)
    media.get_file.side_effect = RuntimeError("bu yerda to'xtaymiz")
    msg = make_message(video=media)

    with pytest.raises(RuntimeError):
        await main.handle_video(SimpleNamespace(message=msg), local_context)

    assert replies(msg)[0].startswith("Videongizni oldim")
    media.get_file.assert_called_once()


async def test_over_4gb_is_refused_even_with_bridge(local_context):
    media = make_media(5 * 1024 * 1024 * 1024)
    msg = make_message(video=media)

    await main.handle_video(SimpleNamespace(message=msg), local_context)

    text = replies(msg)[0]
    assert "juda katta" in text
    assert "4.0 GB" in text
    media.get_file.assert_not_called()


async def test_too_big_to_send_back_is_explained(gap_video, local_context, tmp_path, monkeypatch):
    # Haqiqiy 2 GB fayl yaratmaslik uchun yuborish chegarasini vaqtincha kichraytiramiz.
    monkeypatch.setattr(main.video, "max_send_size", lambda local_mode: 1000)
    server_file = tmp_path / "videos" / "big.mp4"
    server_file.parent.mkdir()
    shutil.copy(gap_video, server_file)
    msg = make_message(video=make_media(server_file.stat().st_size, file_path=str(server_file)))

    await main.handle_video(SimpleNamespace(message=msg), local_context)

    assert "yubora olmayman" in replies(msg)[-1]
    msg.reply_video.assert_not_called()
    assert not server_file.exists()  # baribir tozalanadi


async def test_broken_video_gives_friendly_error(tmp_path, cloud_context):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"bu video emas")
    msg = make_message(video=make_media(bad.stat().st_size, bad))

    await main.handle_video(SimpleNamespace(message=msg), cloud_context)

    assert replies(msg)[-1] == main.ERROR_TEXT
    msg.reply_video.assert_not_called()


async def test_broken_video_from_bridge_is_still_deleted(tmp_path, local_context):
    bad = tmp_path / "videos" / "bad.mp4"
    bad.parent.mkdir()
    bad.write_bytes(b"bu video emas")
    msg = make_message(video=make_media(bad.stat().st_size, file_path=str(bad)))

    await main.handle_video(SimpleNamespace(message=msg), local_context)

    assert replies(msg)[-1] == main.ERROR_TEXT
    assert not bad.exists()


# --- Faqat ruxsat berilganlarga javob berish ---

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
    cfg = Config(token=FAKE_TOKEN, allowed_user_ids=(OWNER_ID, FRIEND_ID))
    app = main.build_application(cfg)

    for user_id in (OWNER_ID, FRIEND_ID):
        assert handlers_that_accept(app, make_update(user_id, text="/start"))
        assert handlers_that_accept(app, make_update(user_id, with_video=True))

    assert not handlers_that_accept(app, make_update(STRANGER_ID, text="/start"))
    assert not handlers_that_accept(app, make_update(STRANGER_ID, with_video=True))


def test_bridge_settings_are_applied():
    cfg = Config(token=FAKE_TOKEN, allowed_user_ids=(OWNER_ID,), api_url="http://bridge:8081")
    app = main.build_application(cfg)
    assert app.bot.local_mode is True
    assert app.bot.base_url.startswith("http://bridge:8081/bot")
    assert app.bot.base_file_url.startswith("http://bridge:8081/file/bot")


def test_without_bridge_uses_normal_telegram():
    app = main.build_application(Config(token=FAKE_TOKEN, allowed_user_ids=(OWNER_ID,)))
    assert app.bot.local_mode is False
    assert app.bot.base_url.startswith("https://api.telegram.org/bot")


# --- Oddiy serverdan bir marta chiqish ---

class FakeCloudBot:
    calls = 0
    error = None

    def __init__(self, token):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def log_out(self):
        FakeCloudBot.calls += 1
        if FakeCloudBot.error:
            raise FakeCloudBot.error
        return True


@pytest.fixture
def fake_cloud(monkeypatch):
    FakeCloudBot.calls = 0
    FakeCloudBot.error = None
    monkeypatch.setattr(main, "Bot", FakeCloudBot)
    return FakeCloudBot


async def test_logs_out_from_cloud_only_once(fake_cloud, tmp_path):
    cfg = Config(token=FAKE_TOKEN, allowed_user_ids=(1,), api_url="http://b:8081", work_dir=str(tmp_path))
    await main._log_out_from_cloud(cfg)
    await main._log_out_from_cloud(cfg)
    assert fake_cloud.calls == 1
    assert (tmp_path / main.CLOUD_LOGOUT_MARKER).exists()


async def test_logout_retried_after_network_error(fake_cloud, tmp_path):
    from telegram.error import NetworkError

    cfg = Config(token=FAKE_TOKEN, allowed_user_ids=(1,), api_url="http://b:8081", work_dir=str(tmp_path))
    fake_cloud.error = NetworkError("internet yo'q")
    await main._log_out_from_cloud(cfg)
    assert not (tmp_path / main.CLOUD_LOGOUT_MARKER).exists()

    fake_cloud.error = None
    await main._log_out_from_cloud(cfg)
    assert (tmp_path / main.CLOUD_LOGOUT_MARKER).exists()


async def test_already_logged_out_is_fine(fake_cloud, tmp_path):
    from telegram.error import BadRequest

    cfg = Config(token=FAKE_TOKEN, allowed_user_ids=(1,), api_url="http://b:8081", work_dir=str(tmp_path))
    fake_cloud.error = BadRequest("Logged out")
    await main._log_out_from_cloud(cfg)
    assert (tmp_path / main.CLOUD_LOGOUT_MARKER).exists()


async def test_started_message_only_after_connection(fake_cloud, tmp_path, caplog):
    """O'rnatish fayli shu yozuvga qaraydi — u aloqa o'rnatilgandan keyingina chiqishi kerak."""
    import logging

    cfg = Config(token=FAKE_TOKEN, allowed_user_ids=(1,), api_url="http://b:8081", work_dir=str(tmp_path))
    app = main.build_application(cfg)
    with caplog.at_level(logging.INFO):
        await main._post_init(app)
    assert "Bot ishga tushdi (ko'prik orqali, 4 GB gacha)" in caplog.text
