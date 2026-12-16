"""Telegram bot: video qabul qiladi, ma'lumot beradi va qaytarib yuboradi.

Ikki rejimda ishlaydi:
- oddiy: Telegram'ning umumiy serveri orqali (video 20 MB gacha);
- ko'prik: o'zimizning Local Bot API Server orqali (4 GB gacha qabul qiladi, 2 GB gacha qaytaradi).
"""
import asyncio
import logging
import subprocess
import tempfile
from pathlib import Path

from telegram import Bot, Update
from telegram.error import BadRequest, NetworkError, TelegramError
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from bot import video
from bot.config import Config, load_config

logger = logging.getLogger(__name__)

# Katta videolarni yuklash/yuborish uzoq davom etishi mumkin.
LONG_TIMEOUT = 30 * 60
# Ko'prik yoqilgandan keyin bir marta oddiy serverdan chiqilganini belgilovchi fayl.
CLOUD_LOGOUT_MARKER = ".cloud_logged_out"

WELCOME_TEXT = (
    "Assalomu alaykum! 👋\n"
    "Men montaj botman. Menga video yuboring — men uni qabul qilib, "
    "davomiyligi va hajmini aytaman, keyin gapirilmagan jim joylarni kesib, "
    "qisqargan videoni qaytaraman ✂️"
)
TOO_BIG_TEXT = (
    "Kechirasiz, bu video juda katta ({size}). 😔\n"
    "Men faqat {limit} gacha bo'lgan videoni qabul qila olaman.\n"
    "Iltimos, videoni qisqartiring yoki sifatini pasaytirib, qaytadan yuboring."
)
RECEIVED_TEXT = "Videongizni oldim ✅ Tekshiryapman..."
INFO_TEXT = "📹 Davomiyligi: {duration}\n📦 Hajmi: {size}"
CUTTING_TEXT = "✂️ Jim joylarni kesyapman... Uzun videoda bu bir necha daqiqa olishi mumkin."
CUT_CAPTION = "✂️ Jimlik kesildi: {before} → {after} ({removed} qisqardi)"
NO_SILENCE_TEXT = "Videoda kesiladigan jim joy topilmadi — u allaqachon ixcham 👍"
NO_AUDIO_TEXT = "Videoda ovoz yo'q, shuning uchun jim joylarni aniqlab bo'lmadi."
CUT_ERROR_TEXT = "Jim joylarni kesishda xatolik bo'ldi. Iltimos, boshqa video yuborib ko'ring."
CANT_SEND_BACK_TEXT = (
    "Tayyor video {size} — Telegram botlarga {limit} dan katta faylni yuborishga ruxsat bermaydi, "
    "shuning uchun uni yubora olmayman. Videoni qisqaroq qilib yuborib ko'ring."
)
ERROR_TEXT = "Videoni o'qishda xatolik bo'ldi. Iltimos, boshqa video yuborib ko'ring."


def _get_video(message):
    """Xabardan videoni oladi: oddiy video yoki fayl sifatida yuborilgan video."""
    if message.video:
        return message.video
    doc = message.document
    if doc and (doc.mime_type or "").startswith("video/"):
        return doc
    return None


def _settings(context) -> Config:
    return context.bot_data["config"]


def _server_local_path(file_path):
    """Ko'prik rejimida Telegram fayl manzili o'rniga diskdagi yo'lni beradi."""
    if file_path and Path(file_path).is_absolute():
        return Path(file_path)
    return None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(WELCOME_TEXT)


async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config = _settings(context)
    message = update.message
    media = _get_video(message)
    if media is None:
        return

    limit = video.max_size(config.local_mode)
    if video.is_too_big(media.file_size, limit):
        await message.reply_text(
            TOO_BIG_TEXT.format(
                size=video.format_size(media.file_size), limit=video.format_size(limit)
            )
        )
        return

    await message.reply_text(RECEIVED_TEXT)

    work_dir = Path(config.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    server_copy = None
    try:
        with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
            # Ko'prik ham shu papkadagi fayllarni o'qiy olishi kerak (keyingi montaj uchun).
            Path(tmp).chmod(0o755)

            tg_file = await media.get_file(read_timeout=LONG_TIMEOUT)
            server_copy = _server_local_path(tg_file.file_path)
            if server_copy is not None:
                # Ko'prik videoni allaqachon diskka yuklab qo'ygan — nusxa olish shart emas.
                path = server_copy
            else:
                path = Path(tmp) / "video.mp4"
                await tg_file.download_to_drive(custom_path=path, read_timeout=LONG_TIMEOUT)

            try:
                info = await asyncio.to_thread(video.describe, path)
            except (video.VideoError, OSError):
                logger.exception("Videoni o'qib bo'lmadi")
                await message.reply_text(ERROR_TEXT)
                return

            await message.reply_text(
                INFO_TEXT.format(
                    duration=video.format_duration(info["duration"]),
                    size=video.format_size(info["size"]),
                )
            )

            await message.reply_text(CUTTING_TEXT)
            result_path = Path(tmp) / "jimliksiz.mp4"
            try:
                # ffmpeg uzoq ishlaydi — bot bu vaqtda "qotib qolmasligi" uchun alohida oqimda.
                result = await asyncio.to_thread(video.cut_silences, path, result_path)
            except (video.VideoError, OSError, subprocess.TimeoutExpired):
                logger.exception("Jimlikni kesib bo'lmadi")
                await message.reply_text(CUT_ERROR_TEXT)
                return

            if result["status"] == "no_audio":
                await message.reply_text(NO_AUDIO_TEXT)
                return
            if result["status"] == "no_silence":
                await message.reply_text(NO_SILENCE_TEXT)
                return

            # Ko'prikdagi asl nusxa endi kerak emas — diskni darhol bo'shatamiz.
            if server_copy is not None:
                server_copy.unlink(missing_ok=True)

            out_size = result_path.stat().st_size
            send_limit = video.max_send_size(config.local_mode)
            if out_size > send_limit:
                await message.reply_text(
                    CANT_SEND_BACK_TEXT.format(
                        size=video.format_size(out_size),
                        limit=video.format_size(send_limit),
                    )
                )
                return
            await message.reply_video(
                video=result_path,
                caption=CUT_CAPTION.format(
                    before=video.format_duration(result["before"]),
                    after=video.format_duration(result["after"]),
                    removed=video.format_duration(result["removed"]),
                ),
                supports_streaming=True,
                read_timeout=LONG_TIMEOUT,
                write_timeout=LONG_TIMEOUT,
            )
    finally:
        # Ko'prik saqlagan videoni o'chiramiz, aks holda disk to'lib qoladi.
        if server_copy is not None:
            server_copy.unlink(missing_ok=True)


async def _log_out_from_cloud(config: Config) -> None:
    """Ko'prikka o'tishda Telegram oddiy serveridan bir marta chiqish kerak (Telegram talabi)."""
    marker = Path(config.work_dir) / CLOUD_LOGOUT_MARKER
    if marker.exists():
        return
    try:
        async with Bot(config.token) as cloud_bot:
            await cloud_bot.log_out()
        logger.info("Oddiy Telegram serveridan chiqildi, endi faqat ko'prik ishlatiladi")
    except TelegramError as exc:
        if isinstance(exc, NetworkError) and not isinstance(exc, BadRequest):
            # Internet uzilgan bo'lsa — keyingi ishga tushishda yana urinib ko'ramiz.
            logger.warning("Oddiy serverga ulanib bo'lmadi, keyingi safar qayta urinaman: %s", exc)
            return
        # Masalan, oldin chiqilgan bo'lsa. Bu xavfli emas.
        logger.warning("Oddiy serverdan chiqib bo'lmadi (ehtimol oldin chiqilgan): %s", exc)
    marker.write_text("ok\n")


async def _post_init(app: Application) -> None:
    # Bu yerga yetib kelindi — demak Telegram (yoki ko'prik) bilan aloqa bor.
    config: Config = app.bot_data["config"]
    Path(config.work_dir).mkdir(parents=True, exist_ok=True)
    if config.local_mode:
        await _log_out_from_cloud(config)
    removed = video.cleanup_old_files(config.work_dir, config.files_dir)
    if removed:
        logger.info("Eski vaqtinchalik fayllar o'chirildi: %d ta", removed)
    logger.info(
        "Bot ishga tushdi (%s), ruxsat berilganlar soni: %d",
        "ko'prik orqali, 4 GB gacha" if config.local_mode else "oddiy rejim, 20 MB gacha",
        len(config.allowed_user_ids),
    )


def build_application(config: Config) -> Application:
    builder = (
        Application.builder()
        .token(config.token)
        .post_init(_post_init)
        # Ko'prik birinchi marta Telegram'ga ulanayotganda sekin javob berishi mumkin.
        .connect_timeout(30)
        .read_timeout(30)
    )
    if config.local_mode:
        builder = (
            builder.base_url(f"{config.api_url}/bot")
            .base_file_url(f"{config.api_url}/file/bot")
            .local_mode(True)
        )
    app = builder.build()
    app.bot_data["config"] = config

    allowed = filters.User(user_id=list(config.allowed_user_ids))
    app.add_handler(CommandHandler("start", start, filters=allowed))
    app.add_handler(
        MessageHandler(allowed & (filters.VIDEO | filters.Document.VIDEO), handle_video)
    )
    return app


def main() -> None:
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO
    )
    # Tokenning o'zi log'larga chiqmasligi uchun httpx so'rov log'larini o'chiramiz.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    config = load_config()
    app = build_application(config)
    logger.info("Telegram'ga ulanyapman...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
