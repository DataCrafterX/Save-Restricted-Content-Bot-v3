# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

import os
import sys
from dotenv import load_dotenv

load_dotenv()


def _parse_int(value, default=None):
    if value is None:
        return default
    value = str(value).strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _parse_int_list(value):
    ids = []
    if not value:
        return ids
    for item in str(value).replace(",", " ").split():
        parsed = _parse_int(item)
        if parsed is not None:
            ids.append(parsed)
    return ids


def _clean_cookies(value):
    if not value:
        return ""
    lines = [
        line for line in str(value).splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    return str(value).strip() if lines else ""


# ─── BOT / DATABASE CONFIG ──────────────────────────────────────────────────────
API_ID = _parse_int(os.getenv("API_ID", ""))
API_HASH = os.getenv("API_HASH", "").strip()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
MONGO_DB = os.getenv("MONGO_DB", "").strip()
DB_NAME = os.getenv("DB_NAME", "telegram_downloader").strip() or "telegram_downloader"

# ─── PERSONAL / OPTIONAL CONFIG ─────────────────────────────────────────────────
BOT_NAME = os.getenv("BOT_NAME", "Save Restricted Content Bot").strip() or "Save Restricted Content Bot"
OWNER_ID = _parse_int_list(os.getenv("OWNER_ID", ""))  # optional space-separated user IDs
STRING = os.getenv("STRING", "").strip() or None  # optional premium user session string for >2GB uploads
LOG_GROUP = _parse_int(os.getenv("LOG_GROUP", ""), default=None)  # optional; needed only if STRING is used for >2GB uploads
MAX_BATCH_LIMIT = _parse_int(os.getenv("MAX_BATCH_LIMIT", "500"), default=500)

# ─── SECURITY KEYS ──────────────────────────────────────────────────────────────
# Used to encrypt/decrypt Telegram user sessions stored in MongoDB.
# Change these in your .env file before logging in for the first time.
MASTER_KEY = os.getenv("MASTER_KEY", "gK8HzLfT9QpViJcYeB5wRa3DmN7P2xUq")
IV_KEY = os.getenv("IV_KEY", "s7Yx5CpVmE3F")

# ─── COOKIES HANDLING (OPTIONAL, FOR YT-DLP) ────────────────────────────────────
# You can paste Netscape-format cookies in .env or load from cookie files below.
YT_COOKIES = _clean_cookies(os.getenv("YT_COOKIES", ""))
INSTA_COOKIES = _clean_cookies(os.getenv("INSTA_COOKIES", ""))


def validate_config():
    missing = []
    if not API_ID:
        missing.append("API_ID (integer from https://my.telegram.org)")
    if not API_HASH:
        missing.append("API_HASH (from https://my.telegram.org)")
    if not BOT_TOKEN:
        missing.append("BOT_TOKEN (from @BotFather)")
    if not MONGO_DB:
        missing.append("MONGO_DB (MongoDB connection URI)")

    if missing:
        print("Missing or invalid required environment variables in .env:")
        for item in missing:
            print(f"  - {item}")
        print("\nCopy .env.example to .env, fill in your values, and run again.")
        sys.exit(1)
