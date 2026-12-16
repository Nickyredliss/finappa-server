#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Создан .env. Заполни BOT_TOKEN, ADMIN_IDS и BROKER_LINK, потом запусти снова."
  exit 1
fi

if ! grep -q '^BOT_TOKEN=.\+' .env; then
  echo "BOT_TOKEN пуст. Создай бота в @BotFather и впиши токен в .env"
  exit 1
fi

source .venv/bin/activate
exec python -u -m app.main
