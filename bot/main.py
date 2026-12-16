"""Telegram bot: video qabul qiladi, ma'lumot beradi va qaytarib yuboradi."""
import logging
import tempfile
from pathlib import Path

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from bot import video
from bot.config import load_config

logger = logging.getLogger(__name__)

WELCOME_TEXT = (
    "Assalomu alaykum! 👋\n"
    "Men montaj botman. Menga video yuboring — men uni qabul qilib, "
    "davomiyligi va hajmini aytaman."
)
TOO_BIG_TEXT = (
    "Kechirasiz, bu video juda katta ({size}). 😔\n"
    "Telegram botlarga faqat 20 MB gacha bo'lgan videoni yuklab olishga ruxsat beradi.\n"
    "Iltimos, videoni qisqartiring yoki sifatini pasaytirib, qaytadan yuboring."
)
RECEIVED_TEXT = "Videongizni oldim ✅ Tekshiryapman..."
INFO_TEXT = "📹 Davomiyligi: {duration}\n📦 Hajmi: {size}"
ERROR_TEXT = "Videoni o'qishda xatolik bo'ldi. Iltimos, boshqa video yuborib ko'ring."


def _get_video(message):
    """Xabardan videoni oladi: oddiy video yoki fayl sifatida yuborilgan video."""
    if message.video:
        return message.video
    doc = message.document
    if doc and (doc.mime_type or "").startswith("video/"):
        return doc
    return None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(WELCOME_TEXT)


async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    media = _get_video(message)
    if media is None:
        return

    if video.is_too_big(media.file_size):
        await message.reply_text(TOO_BIG_TEXT.format(size=video.format_size(media.file_size)))
        return

    await message.reply_text(RECEIVED_TEXT)

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "video.mp4"
        tg_file = await media.get_file()
        await tg_file.download_to_drive(custom_path=path)

        try:
            info = video.describe(path)
        except video.VideoError:
            logger.exception("Videoni o'qib bo'lmadi")
            await message.reply_text(ERROR_TEXT)
            return

        await message.reply_text(
            INFO_TEXT.format(
                duration=video.format_duration(info["duration"]),
                size=video.format_size(info["size"]),
            )
        )
        with path.open("rb") as fh:
            await message.reply_video(video=fh, caption="Mana videongiz 🎬")


def build_application(token: str, allowed_user_ids) -> Application:
    app = Application.builder().token(token).build()
    owner_only = filters.User(user_id=list(allowed_user_ids))
    app.add_handler(CommandHandler("start", start, filters=owner_only))
    app.add_handler(
        MessageHandler(owner_only & (filters.VIDEO | filters.Document.VIDEO), handle_video)
    )
    return app


def main() -> None:
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO
    )
    # Tokenning o'zi log'larga chiqmasligi uchun httpx so'rov log'larini o'chiramiz.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    config = load_config()
    app = build_application(config.token, config.allowed_user_ids)
    logger.info("Bot ishga tushdi, ruxsat berilganlar soni: %d", len(config.allowed_user_ids))
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
