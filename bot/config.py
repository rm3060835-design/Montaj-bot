"""Sozlamalarni muhit o'zgaruvchilaridan (environment variables) o'qish.

Token hech qachon kodda saqlanmaydi: u faqat TELEGRAM_BOT_TOKEN
maxfiy sozlamasidan olinadi.
"""
import os
import re
from dataclasses import dataclass


class ConfigError(Exception):
    """Sozlama yetishmasa yoki noto'g'ri bo'lsa."""


@dataclass(frozen=True)
class Config:
    token: str
    allowed_user_ids: tuple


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

    return Config(token=token, allowed_user_ids=tuple(dict.fromkeys(ids)))
