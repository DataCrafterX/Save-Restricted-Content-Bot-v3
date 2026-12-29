#!/usr/bin/env bash
set -euo pipefail

# Start lightweight HTTP health server on $PORT (Render/Koyeb/Hugging Face)
python3 app.py &
WEB_PID=$!

cleanup() {
  kill "$WEB_PID" 2>/dev/null || true
}
trap cleanup EXIT

# Run the Telegram bot in the foreground so container restarts cleanly on exit
exec python3 main.py
