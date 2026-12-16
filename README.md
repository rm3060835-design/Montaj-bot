# Montaj-bot

Telegram bot (1-bosqich): video qabul qiladi, davomiyligi va hajmini aytadi, videoni qaytarib yuboradi.
Faqat ruxsat berilgan odamlarga javob beradi.

## Sozlamalar (server sozlamalarida beriladi, kodda emas)

| Nomi | Nima |
|---|---|
| `TELEGRAM_BOT_TOKEN` | @BotFather bergan token (maxfiy) |
| `ALLOWED_USER_ID` | Ruxsat berilgan Telegram ID raqamlar, vergul bilan: `111,222,333` (ID'ni @userinfobot dan bilish mumkin) |

## Fayllar

- `bot/main.py` — Telegram bilan ishlash (xabarlar, javoblar)
- `bot/video.py` — video bilan ishlash (keyin kesish va montaj shu yerga qo'shiladi)
- `bot/config.py` — sozlamalarni o'qish
- `Dockerfile` — serverga qo'yish uchun (ffmpeg bilan birga)
- `tests/` — tokensiz ishlaydigan testlar

## Ishga tushirish

```bash
docker build -t montaj-bot .
docker run -d --restart unless-stopped \
  -e TELEGRAM_BOT_TOKEN=... -e ALLOWED_USER_ID=... montaj-bot
```

## Testlar

```bash
pip install -r requirements-dev.txt
pytest
```
