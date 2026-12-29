#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Save Restricted Content Bot — Termux (Android) Setup ==="

# 1. Prebuilt Termux packages (avoids slow/failing Rust & C++ pip builds on phone)
pkg update -y && pkg upgrade -y
pkg install -y git python ffmpeg aria2 clang make libjpeg-turbo zlib python-cryptography python-pillow nano

# 2. Virtual environment inheriting Termux's prebuilt cryptography & Pillow
if [ ! -d ".venv" ]; then
  echo "Creating virtual environment (.venv)..."
  python -m venv --system-site-packages .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "Installing Python dependencies (Termux-friendly)..."
pip install --upgrade pip wheel
pip install -r requirements-termux.txt
python -c "import tgcrypto; print('tgcrypto OK (fast MTProto crypto enabled)')" || echo "WARNING: tgcrypto failed to install; downloads/uploads will be slower."

# 3. Create .env if missing
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo ""
  echo "Created .env from .env.example."
  echo "IMPORTANT: Edit .env and fill in API_ID, API_HASH, and BOT_TOKEN."
else
  echo ".env already exists; keeping your existing values."
fi

chmod +x "$SCRIPT_DIR/run.sh"

echo ""
echo "=== Termux setup complete! ==="
echo "Next steps:"
echo "  1. Edit .env with your credentials:   nano .env"
echo "  2. Start the bot (with wake-lock):    ./run.sh"
echo ""
echo "Note: Settings are saved locally in bot_data.db (tiny SQLite file, no MongoDB needed)."
