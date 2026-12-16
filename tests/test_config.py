import pytest

from bot.config import ConfigError, load_config


def test_loads_values():
    cfg = load_config({"TELEGRAM_BOT_TOKEN": "fake-token", "ALLOWED_USER_ID": " 12345 "})
    assert cfg.token == "fake-token"
    assert cfg.allowed_user_ids == (12345,)


def test_loads_several_ids():
    cfg = load_config({"TELEGRAM_BOT_TOKEN": "x", "ALLOWED_USER_ID": "111, 222;333 444,111"})
    assert cfg.allowed_user_ids == (111, 222, 333, 444)


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"TELEGRAM_BOT_TOKEN": "", "ALLOWED_USER_ID": "1"},
        {"TELEGRAM_BOT_TOKEN": "x"},
        {"TELEGRAM_BOT_TOKEN": "x", "ALLOWED_USER_ID": "abc"},
        {"TELEGRAM_BOT_TOKEN": "x", "ALLOWED_USER_ID": "111, abc"},
        {"TELEGRAM_BOT_TOKEN": "x", "ALLOWED_USER_ID": " , "},
    ],
)
def test_missing_or_bad_values(env):
    with pytest.raises(ConfigError):
        load_config(env)


def test_bridge_settings():
    cfg = load_config({
        "TELEGRAM_BOT_TOKEN": "x",
        "ALLOWED_USER_ID": "1",
        "TELEGRAM_API_URL": "http://telegram-bot-api:8081/",
        "WORK_DIR": "/data/work",
        "FILES_DIR": "/data",
    })
    assert cfg.local_mode
    assert cfg.api_url == "http://telegram-bot-api:8081"
    assert cfg.work_dir == "/data/work"
    assert cfg.files_dir == "/data"


def test_no_bridge_by_default():
    cfg = load_config({"TELEGRAM_BOT_TOKEN": "x", "ALLOWED_USER_ID": "1"})
    assert not cfg.local_mode
    assert cfg.work_dir  # vaqtinchalik papka avtomatik tanlanadi


def test_bad_bridge_url():
    with pytest.raises(ConfigError):
        load_config({"TELEGRAM_BOT_TOKEN": "x", "ALLOWED_USER_ID": "1", "TELEGRAM_API_URL": "bridge:8081"})
