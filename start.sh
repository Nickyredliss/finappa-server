#!/bin/sh
set -e
cd /app
export DB_PATH="${DB_PATH:-${DATA_DIR:-/app/data}/bot.db}"
export POSTBACK_PORT="${POSTBACK_PORT:-8081}"
echo "bot DB_PATH=$DB_PATH postback port=$POSTBACK_PORT"
(cd bot && exec python3 -m app.main) &
exec node server.js
