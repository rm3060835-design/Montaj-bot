#!/usr/bin/env bash
# Montaj-bot'ni serverga o'rnatadi yoki yangilaydi.
# Ubuntu 22.04 / 24.04 uchun. root sifatida ishga tushiriladi.
# Qayta ishga tushirilsa — kodni yangilaydi, sozlamalarga tegmaydi.
# Sozlamalarni qaytadan kiritish uchun:  RESET_ENV=1 bash setup.sh
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/rm3060835-design/Montaj-bot.git}"
BRANCH="${BRANCH:-claude/telegram-bot-uzbek-r8j721}"
DIR="${DIR:-/opt/montaj-bot}"

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mXATO: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "Bu faylni root sifatida ishga tushiring."

# Qiymatni so'raydi. Agar u allaqachon muhitda berilgan bo'lsa, so'ramaydi.
# ask <nomi> <tushuntirish> <tekshiruv-regex> [secret]
ask() {
  local name="$1" prompt="$2" pattern="$3" secret="${4:-}" value="${!1:-}"
  while ! [[ "$value" =~ $pattern ]]; do
    [ -n "$value" ] && echo "  Noto'g'ri ko'rinishda. Qaytadan kiriting."
    if [ -n "$secret" ]; then
      read -rsp "$prompt: " value </dev/tty; echo
    else
      read -rp "$prompt: " value </dev/tty
    fi
    value="$(printf '%s' "$value" | tr -d '[:space:]')"
  done
  printf -v "$name" '%s' "$value"
}

step "1/5 Kerakli dasturlarni o'rnatyapman (bir necha daqiqa)"
export DEBIAN_FRONTEND=noninteractive
if ! command -v git >/dev/null; then
  apt-get update -qq && apt-get install -y -qq git >/dev/null
fi
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  apt-get update -qq
  apt-get install -y -qq docker.io docker-compose-v2 docker-buildx >/dev/null
  systemctl enable --now docker >/dev/null 2>&1 || true
fi
docker compose version >/dev/null 2>&1 || fail "Docker o'rnatilmadi."
echo "  Tayyor."

step "2/5 Zaxira xotira (swap) qo'shyapman"
if swapon --show 2>/dev/null | grep -q .; then
  echo "  Allaqachon bor."
elif fallocate -l 2G /swapfile 2>/dev/null && chmod 600 /swapfile \
    && mkswap /swapfile >/dev/null && swapon /swapfile 2>/dev/null; then
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  echo "  2 GB qo'shildi."
else
  rm -f /swapfile
  echo "  Qo'shib bo'lmadi — muhim emas, davom etaman."
fi

step "3/5 Bot kodini yuklab olyapman"
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" fetch -q origin "$BRANCH"
  git -C "$DIR" reset -q --hard FETCH_HEAD
  echo "  Yangilandi."
else
  git clone -q --branch "$BRANCH" "$REPO_URL" "$DIR"
  echo "  Yuklab olindi: $DIR"
fi

step "4/5 Maxfiy sozlamalar"
ENV_FILE="$DIR/.env"
if [ -f "$ENV_FILE" ] && [ "${RESET_ENV:-}" != "1" ]; then
  echo "  Oldin kiritilgan sozlamalar ishlatiladi."
else
  echo "  Yozayotganingiz ekranda ko'rinmasligi mumkin — bu normal. Yozib/qo'yib, Enter bosing."
  ask TELEGRAM_BOT_TOKEN "Bot tokeni (@BotFather)" '^[0-9]+:[A-Za-z0-9_-]{30,}$' secret
  ask ALLOWED_USER_ID "Ruxsat berilgan ID'lar (vergul bilan)" '^[0-9]+(,[0-9]+)*$'
  ask TELEGRAM_API_ID "api_id (faqat raqam)" '^[0-9]+$'
  ask TELEGRAM_API_HASH "api_hash" '^[0-9a-fA-F]{32}$' secret
  (
    umask 077
    {
      echo "TELEGRAM_BOT_TOKEN=$TELEGRAM_BOT_TOKEN"
      echo "ALLOWED_USER_ID=$ALLOWED_USER_ID"
      echo "TELEGRAM_API_ID=$TELEGRAM_API_ID"
      echo "TELEGRAM_API_HASH=$TELEGRAM_API_HASH"
    } > "$ENV_FILE"
  )
  echo "  Saqlandi (faqat shu serverda, faqat root o'qiy oladi)."
fi

step "5/5 Botni ishga tushiryapman (birinchi marta 3-5 daqiqa)"
cd "$DIR"
docker compose up -d --build --remove-orphans

echo "  Bot ishga tushishini kutyapman..."
for _ in $(seq 1 30); do
  if docker compose logs bot 2>/dev/null | grep -q "Bot ishga tushdi"; then
    printf '\n\033[1;32m✅ Tayyor! Telegram'"'"'da botingizga /start yozing.\033[0m\n'
    exit 0
  fi
  sleep 3
done

echo
echo "Bot hali ishga tushmadi. Oxirgi yozuvlar:"
docker compose logs --tail 30 bot telegram-bot-api
fail "Yuqoridagi yozuvlarni (tokensiz) Claude'ga yuboring."
