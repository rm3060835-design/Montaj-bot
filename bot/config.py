"""Sozlamalarni muhit o'zgaruvchilaridan (environment variables) o'qish.

Token hech qachon kodda saqlanmaydi: u faqat TELEGRAM_BOT_TOKEN
maxfiy sozlamasidan olinadi.
"""
import os
from dataclasses import dataclass


class ConfigError(Exception):
    """Sozlama yetishmasa yoki noto'g'ri bo'lsa."""


@dataclass(frozen=True)
class Config:
    token: str
    allowed_user_id: int


def load_config(env=None) -> Config:
    env = os.environ if env is None else env

    token = (env.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not token:
        raise ConfigError("TELEGRAM_BOT_TOKEN sozlamasi berilmagan.")

    raw_id = (env.get("ALLOWED_USER_ID") or "").strip()
    if not raw_id:
        raise ConfigError("ALLOWED_USER_ID sozlamasi berilmagan.")
    try:
        allowed_user_id = int(raw_id)
    except ValueError:
        raise ConfigError("ALLOWED_USER_ID faqat raqamlardan iborat bo'lishi kerak.") from None

    return Config(token=token, allowed_user_id=allowed_user_id)
