#!/bin/sh
set -e
cd /app
export DB_PATH="${DB_PATH:-${DATA_DIR:-/app/data}/bot.db}"
echo "bot DB_PATH=$DB_PATH"
(cd bot && exec python3 -m app.main) &
exec node server.js
