"""Sozlamalarni muhit o'zgaruvchilaridan (environment variables) o'qish.

Token va boshqa maxfiy kalitlar hech qachon kodda saqlanmaydi: ular faqat
server sozlamalaridan olinadi.
"""
import os
import re
import tempfile
from dataclasses import dataclass


class ConfigError(Exception):
    """Sozlama yetishmasa yoki noto'g'ri bo'lsa."""


@dataclass(frozen=True)
class Config:
    token: str
    allowed_user_ids: tuple
    # Ko'prik (Local Bot API Server) manzili. Bo'sh bo'lsa — oddiy Telegram serveri.
    api_url: str = ""
    # Videolar vaqtincha saqlanadigan papka.
    work_dir: str = ""
    # Ko'prik yuklab olgan fayllar turadigan papka (eski fayllarni tozalash uchun).
    files_dir: str = ""

    @property
    def local_mode(self) -> bool:
        return bool(self.api_url)


def load_config(env=None) -> Config:
    env = os.environ if env is None else env

    token = (env.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not token:
        raise ConfigError("TELEGRAM_BOT_TOKEN sozlamasi berilmagan.")

    # Bir nechta ID vergul yoki bo'sh joy bilan ajratib yoziladi: "111, 222 333"
    parts = [p for p in re.split(r"[,;\s]+", env.get("ALLOWED_USER_ID") or "") if p]
    if not parts:
        raise ConfigError("ALLOWED_USER_ID sozlamasi berilmagan.")
    ids = []
    for part in parts:
        try:
            ids.append(int(part))
        except ValueError:
            raise ConfigError(
                f"ALLOWED_USER_ID ichida noto'g'ri qiymat: {part!r}. "
                "Faqat raqamlar, vergul bilan ajratilgan bo'lishi kerak."
            ) from None

    api_url = (env.get("TELEGRAM_API_URL") or "").strip().rstrip("/")
    if api_url and not re.match(r"^https?://", api_url):
        raise ConfigError("TELEGRAM_API_URL http:// yoki https:// bilan boshlanishi kerak.")

    work_dir = (env.get("WORK_DIR") or "").strip() or tempfile.gettempdir()
    files_dir = (env.get("FILES_DIR") or "").strip()

    return Config(
        token=token,
        allowed_user_ids=tuple(dict.fromkeys(ids)),
        api_url=api_url,
        work_dir=work_dir,
        files_dir=files_dir,
    )
