#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d ".venv" ]; then
  echo "Virtual environment (.venv) not found."
  echo "On Android Termux run: ./setup_termux.sh"
  echo "On Linux/VPS run:      ./setup.sh"
  exit 1
fi

if [ ! -f ".env" ]; then
  echo ".env file not found. Copy .env.example to .env and fill in your credentials."
  exit 1
fi

if command -v termux-wake-lock >/dev/null 2>&1; then
  termux-wake-lock || true
  trap 'termux-wake-unlock >/dev/null 2>&1 || true' EXIT
  echo "Termux wake-lock enabled (keeps bot running when screen turns off)."
fi

# shellcheck disable=SC1091
source .venv/bin/activate
exec python3 main.py
