FROM python:3.12-slim

# ffmpeg: videoni o'qish, keyinchalik kesish va montaj uchun
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot ./bot

RUN useradd --create-home botuser
USER botuser

# TELEGRAM_BOT_TOKEN va ALLOWED_USER_ID server sozlamalarida beriladi, bu yerda emas.
CMD ["python", "-m", "bot.main"]
