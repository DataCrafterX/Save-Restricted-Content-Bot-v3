#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Save Restricted Content Bot Setup ==="

# 1. System dependencies (Debian/Ubuntu)
if command -v apt-get >/dev/null 2>&1; then
  MISSING_PKGS=()
  command -v ffmpeg >/dev/null 2>&1 || MISSING_PKGS+=(ffmpeg)
  command -v python3 >/dev/null 2>&1 || MISSING_PKGS+=(python3)
  python3 -m venv --help >/dev/null 2>&1 || MISSING_PKGS+=(python3-venv)

  if [ ${#MISSING_PKGS[@]} -gt 0 ]; then
    echo "Installing system packages: ${MISSING_PKGS[*]}"
    if [ "$(id -u)" -eq 0 ]; then
      apt-get update && apt-get install -y "${MISSING_PKGS[@]}"
    elif command -v sudo >/dev/null 2>&1; then
      sudo apt-get update && sudo apt-get install -y "${MISSING_PKGS[@]}"
    else
      echo "Warning: Please install manually: ${MISSING_PKGS[*]}"
    fi
  fi
fi

# 2. Python virtual environment
if [ ! -d ".venv" ]; then
  echo "Creating virtual environment (.venv)..."
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "Installing Python dependencies..."
pip install --upgrade pip wheel
pip install -r requirements.txt

# 3. Create .env if missing
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo ""
  echo "Created .env from .env.example."
  echo "IMPORTANT: Edit .env and fill in API_ID, API_HASH, BOT_TOKEN, and MONGO_DB."
else
  echo ".env already exists; keeping your existing values."
fi

chmod +x "$SCRIPT_DIR/run.sh"

echo ""
echo "=== Setup complete! ==="
echo "Next steps:"
echo "  1. Edit .env with your credentials:  nano .env"
echo "  2. Start the bot:                    ./run.sh"
