FROM ubuntu:24.04

# python va ffmpeg (videoni o'qish, keyinchalik kesish va montaj uchun)
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3 python3-venv ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app
COPY requirements.txt .
RUN python3 -m venv /opt/venv && pip install --no-cache-dir -r requirements.txt

COPY bot ./bot

RUN useradd --create-home botuser
USER botuser

# TELEGRAM_BOT_TOKEN va ALLOWED_USER_ID server sozlamalarida beriladi, bu yerda emas.
CMD ["python", "-m", "bot.main"]
