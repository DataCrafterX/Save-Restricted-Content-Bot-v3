# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

import asyncio
import json
import logging
import os
import re
import sqlite3
import threading
import time
from datetime import datetime
from types import SimpleNamespace

from config import DATA_DB_PATH

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

PUBLIC_LINK_PATTERN = re.compile(r"(https?://)?(t\.me|telegram\.me)/([^/]+)(/(\d+))?")
PRIVATE_LINK_PATTERN = re.compile(r"(https?://)?(t\.me|telegram\.me)/c/(\d+)(/(\d+))?")
VIDEO_EXTENSIONS = {"mp4", "mkv", "avi", "mov", "wmv", "flv", "webm", "mpeg", "mpg", "3gp"}


class _LocalUsersCollection:
    """Tiny local SQLite store keeping only user settings and encrypted session strings (~KB)."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self):
        return sqlite3.connect(self.db_path, timeout=10)

    def _init_db(self):
        parent = os.path.dirname(os.path.abspath(self.db_path))
        if parent and not os.path.exists(parent):
            os.makedirs(parent, exist_ok=True)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    data TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _normalize_id(self, query: dict) -> int:
        return int(query["user_id"])

    async def find_one(self, query: dict):
        uid = self._normalize_id(query)
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT data FROM users WHERE user_id = ?", (uid,)).fetchone()
        if not row:
            return None
        doc = json.loads(row[0])
        doc["user_id"] = uid
        return doc

    async def update_one(self, query: dict, update: dict, upsert: bool = False):
        uid = self._normalize_id(query)
        modified = 0
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT data FROM users WHERE user_id = ?", (uid,)).fetchone()
            if row is None:
                if not upsert:
                    return SimpleNamespace(modified_count=0)
                doc = {"user_id": uid}
                existed = False
            else:
                doc = json.loads(row[0])
                doc["user_id"] = uid
                existed = True

            for key, value in update.get("$set", {}).items():
                if doc.get(key) != value:
                    doc[key] = value
                    modified = 1

            for key in update.get("$unset", {}).keys():
                if key in doc:
                    doc.pop(key, None)
                    modified = 1

            if modified or not existed:
                payload = json.dumps(doc, default=str)
                conn.execute(
                    "INSERT INTO users (user_id, data) VALUES (?, ?) "
                    "ON CONFLICT(user_id) DO UPDATE SET data = excluded.data",
                    (uid, payload),
                )
                conn.commit()
                if not existed:
                    modified = 1

        return SimpleNamespace(modified_count=modified)

    async def find_one_with_session(self):
        """Return the single user document containing a session_string, or None if 0 or >1 exist."""
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT user_id, data FROM users").fetchall()
        matches = []
        for uid, raw in rows:
            doc = json.loads(raw)
            if doc.get("session_string"):
                doc["user_id"] = int(uid)
                matches.append(doc)
        return matches[0] if len(matches) == 1 else None


users_collection = _LocalUsersCollection(DATA_DB_PATH)


def parse_target_chat(raw_chat_id, default_chat_id):
    """Parse stored chat_id ('-100123' or '-100123/topic_id') into (chat_id: int, topic_id: int|None)."""
    if not raw_chat_id:
        return int(default_chat_id), None
    raw_str = str(raw_chat_id).strip()
    if not raw_str:
        return int(default_chat_id), None
    try:
        if "/" in raw_str:
            chat_part, topic_part = raw_str.split("/", 1)
            topic_id = int(topic_part.strip()) if topic_part.strip().isdigit() else None
            return int(chat_part.strip()), topic_id
        return int(raw_str), None
    except ValueError:
        return int(default_chat_id), None


def is_private_link(link):
    return bool(PRIVATE_LINK_PATTERN.match(link))


def thumbnail(sender):
    return f"{sender}.jpg" if os.path.exists(f"{sender}.jpg") else None


def hhmmss(seconds):
    return time.strftime("%H:%M:%S", time.gmtime(max(0, int(seconds or 0))))


def E(L):
    L = L.strip()
    private_match = re.match(r"https?://(?:t\.me|telegram\.me)/c/(\d+)(?:/\d+)?/(\d+)", L)
    public_match = re.match(r"https?://(?:t\.me|telegram\.me)/([^/]+)(?:/\d+)?/(\d+)", L)

    if private_match:
        return f"-100{private_match.group(1)}", int(private_match.group(2)), "private"
    elif public_match:
        return public_match.group(1), int(public_match.group(2)), "public"

    return None, None, None


def get_display_name(user):
    if user.first_name and user.last_name:
        return f"{user.first_name} {user.last_name}"
    elif user.first_name:
        return user.first_name
    elif user.last_name:
        return user.last_name
    elif user.username:
        return user.username
    return "Unknown User"


def sanitize_filename(filename):
    return re.sub(r'[<>:"/\\|?*]', "_", filename)


def get_dummy_filename(info):
    file_type = info.get("type", "file")
    extension = {
        "video": "mp4",
        "photo": "jpg",
        "document": "pdf",
        "audio": "mp3",
    }.get(file_type, "bin")

    return f"downloaded_file_{int(time.time())}.{extension}"


async def is_private_chat(event):
    return event.is_private


async def save_user_data(user_id, key, value):
    await users_collection.update_one(
        {"user_id": user_id},
        {"$set": {key: value}},
        upsert=True,
    )


async def get_user_data_key(user_id, key, default=None):
    user_data = await users_collection.find_one({"user_id": int(user_id)})
    return user_data.get(key, default) if user_data else default


async def get_user_data(user_id):
    try:
        return await users_collection.find_one({"user_id": user_id})
    except Exception:
        return None


async def save_user_session(user_id, session_string):
    try:
        await users_collection.update_one(
            {"user_id": user_id},
            {"$set": {"session_string": session_string, "updated_at": datetime.now()}},
            upsert=True,
        )
        logger.info(f"Saved session for user {user_id}")
        return True
    except Exception as e:
        logger.error(f"Error saving session for user {user_id}: {e}")
        return False


async def remove_user_session(user_id):
    try:
        await users_collection.update_one(
            {"user_id": user_id},
            {"$unset": {"session_string": ""}},
        )
        logger.info(f"Removed session for user {user_id}")
        return True
    except Exception as e:
        logger.error(f"Error removing session for user {user_id}: {e}")
        return False


async def save_user_bot(user_id, bot_token):
    try:
        await users_collection.update_one(
            {"user_id": user_id},
            {"$set": {"bot_token": bot_token, "updated_at": datetime.now()}},
            upsert=True,
        )
        logger.info(f"Saved bot token for user {user_id}")
        return True
    except Exception as e:
        logger.error(f"Error saving bot token for user {user_id}: {e}")
        return False


async def remove_user_bot(user_id):
    try:
        await users_collection.update_one(
            {"user_id": user_id},
            {"$unset": {"bot_token": ""}},
        )
        logger.info(f"Removed bot token for user {user_id}")
        return True
    except Exception as e:
        logger.error(f"Error removing bot token for user {user_id}: {e}")
        return False


async def process_text_with_rules(user_id, text):
    if not text:
        return ""

    try:
        replacements = await get_user_data_key(user_id, "replacement_words", {})
        delete_words = await get_user_data_key(user_id, "delete_words", [])

        processed_text = text
        for word, replacement in replacements.items():
            processed_text = processed_text.replace(word, replacement)

        if delete_words:
            words = processed_text.split()
            filtered_words = [w for w in words if w not in delete_words]
            processed_text = " ".join(filtered_words)

        return processed_text
    except Exception as e:
        logger.error(f"Error processing text with rules: {e}")
        return text


async def screenshot(video: str, duration: int, sender: str) -> str | None:
    existing_screenshot = f"{sender}.jpg"
    if os.path.exists(existing_screenshot):
        return existing_screenshot

    time_stamp = hhmmss((duration or 0) // 2)
    output_file = f"thumb_{sender}_{int(time.time())}.jpg"

    cmd = [
        "ffmpeg",
        "-ss", time_stamp,
        "-i", video,
        "-frames:v", "1",
        output_file,
        "-y",
    ]

    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    _, stderr = await process.communicate()

    if os.path.isfile(output_file):
        return output_file
    logger.warning(f"FFmpeg thumbnail error: {stderr.decode(errors='ignore').strip()}")
    return None


async def get_video_metadata(file_path):
    default_values = {"width": 1, "height": 1, "duration": 1}
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,duration",
        "-show_entries", "format=duration",
        "-of", "json",
        file_path,
    ]
    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await process.communicate()
        if process.returncode != 0 or not stdout:
            return default_values

        data = json.loads(stdout.decode(errors="ignore"))
        streams = data.get("streams") or []
        stream = streams[0] if streams else {}
        fmt = data.get("format") or {}

        width = int(stream.get("width") or 1)
        height = int(stream.get("height") or 1)
        raw_duration = stream.get("duration") or fmt.get("duration") or 1
        duration = max(1, round(float(raw_duration)))

        return {"width": max(1, width), "height": max(1, height), "duration": duration}
    except Exception as e:
        logger.error(f"Error in get_video_metadata: {e}")
        return default_values
