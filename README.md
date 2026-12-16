# Montaj-bot

Telegram bot: video qabul qiladi, davomiyligi va hajmini aytadi, gapirilmagan jim joylarni
avtomatik kesib, qisqargan videoni qaytaradi.

Jimlikni kesish sozlamalari `bot/video.py` boshidagi `SILENCE_*` o'zgarmaslarida:
-35 dB dan past ovoz, 0.6 soniyadan uzun pauza kesiladi, gap atrofida 0.15 soniya zaxira qoldiriladi.
Asl ranglar va o'lcham saqlanadi. 1 protsessorli serverda taxminan video uzunligiga teng vaqt oladi.
Faqat ruxsat berilgan odamlarga javob beradi.

Ikki rejimda ishlaydi:

| Rejim | Video hajmi | Qanday ishga tushadi |
|---|---|---|
| Ko'prik bilan (tavsiya) | **4 GB gacha** qabul qiladi, 2 GB gacha qaytaradi | `docker compose up -d --build` |
| Oddiy | 20 MB gacha qabul qiladi, 50 MB gacha qaytaradi | faqat `Dockerfile` |

"Ko'prik" bu Telegram'ning rasmiy **Local Bot API Server** dasturi. U bot bilan bitta serverda ishlaydi.

## Sozlamalar (faqat serverdagi `.env` faylida, kodda emas)

| Nomi | Nima |
|---|---|
| `TELEGRAM_BOT_TOKEN` | @BotFather bergan token |
| `ALLOWED_USER_ID` | Ruxsat berilgan Telegram ID'lar, vergul bilan: `111,222,333` (@userinfobot) |
| `TELEGRAM_API_ID` | Ko'prik uchun: my.telegram.org → API development tools |
| `TELEGRAM_API_HASH` | Ko'prik uchun: o'sha sahifadan |

Namuna: `.env.example`.

## Ko'prik bilan ishga tushirish

Eng oson yo'li: Ubuntu 24.04 VPS'da root sifatida bitta buyruq.
U Docker'ni o'rnatadi, kodni yuklaydi, 4 ta sozlamani so'raydi va botni ishga tushiradi:

```bash
curl -fsSL https://raw.githubusercontent.com/rm3060835-design/Montaj-bot/refs/heads/claude/telegram-bot-uzbek-r8j721/deploy/setup.sh | bash
```

Shu buyruqni qayta ishga tushirsangiz, bot yangilanadi (sozlamalar saqlanib qoladi).
Sozlamalarni o'zgartirish uchun: `curl ... | RESET_ENV=1 bash`.

Qo'lda o'rnatish (Docker o'rnatilgan har qanday serverda):

```bash
git clone <repo> && cd Montaj-bot
cp .env.example .env      # keyin .env ichiga qiymatlarni yozing
docker compose up -d --build
docker compose logs -f bot    # "ko'prik orqali, 4 GB gacha" yozuvi chiqishi kerak
```

Eslatmalar:
- Birinchi ishga tushishda bot Telegram'ning oddiy serveridan avtomatik "chiqadi" (Telegram talabi).
  Shundan keyin botni yana oddiy rejimga qaytarmoqchi bo'lsangiz, 10 daqiqa kutish kerak.
- Ishlatib bo'lingan videolar darhol o'chiriladi, qolib ketganlari esa 6 soatdan keyin tozalanadi.
- Ko'prikning porti tashqariga ochilmaydi.

## Fayllar

- `bot/main.py` — Telegram bilan ishlash (xabarlar, javoblar, ko'prikka ulanish)
- `bot/video.py` — video bilan ishlash: ma'lumot, jimlikni kesish (keyin montaj ham shu yerga)
- `bot/config.py` — sozlamalarni o'qish
- `Dockerfile` — bot (ffmpeg bilan)
- `docker-compose.yml` — bot + ko'prik birga
- `tests/` — tokensiz ishlaydigan testlar (soxta ko'prik bilan to'liq sinov ham bor)

## Testlar

```bash
pip install -r requirements-dev.txt
pytest
```
