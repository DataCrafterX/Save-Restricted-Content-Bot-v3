# ---------------------------------------------------
# File Name: ytdl.py
# Description: Download videos and audio from YouTube, Instagram, and other yt-dlp supported sites.
# Original Author: Gagan (https://github.com/devgaganin/)
# License: MIT License
# ---------------------------------------------------

import asyncio
import logging
import math
import os
import random
import shutil
import string
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import aiofiles
import requests
import yt_dlp
from devgagantools import fast_upload
from mutagen.id3 import APIC, ID3, TIT2, TPE1
from mutagen.mp3 import MP3
from telethon import events
from telethon.tl.types import DocumentAttributeVideo

from config import BOT_NAME, INSTA_COOKIES, YT_COOKIES
from shared_client import app, client
from utils.func import get_user_data_key, get_video_metadata, parse_target_chat, screenshot

logger = logging.getLogger(__name__)

thread_pool = ThreadPoolExecutor(max_workers=4)
ongoing_downloads = {}
user_progress = {}


def _fast_ydl_opts(base_opts):
    """Apply multi-fragment and chunked HTTP tuning (plus aria2c when installed) for faster yt-dlp downloads."""
    opts = dict(base_opts)
    opts.setdefault("concurrent_fragment_downloads", 8)
    opts.setdefault("http_chunk_size", 10 * 1024 * 1024)
    opts.setdefault("buffersize", 1024 * 1024)
    opts.setdefault("retries", 5)
    opts.setdefault("fragment_retries", 5)
    if shutil.which("aria2c"):
        opts["external_downloader"] = "aria2c"
        opts["external_downloader_args"] = ["-x", "8", "-s", "8", "-k", "1M", "--quiet=true"]
    return opts


async def _resolve_ytdl_target(event):
    """If triggered in a channel/group, upload there; if in DM, honor /settings chat_id if set."""
    if event.chat_id < 0:
        return event.chat_id, None
    raw_target = await get_user_data_key(event.sender_id, "chat_id", None)
    return parse_target_chat(raw_target, event.chat_id)


def d_thumbnail(thumbnail_url, save_path):
    try:
        response = requests.get(thumbnail_url, stream=True, timeout=15)
        response.raise_for_status()
        with open(save_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        return save_path
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to download thumbnail: {e}")
        return None


async def extract_audio_async(ydl_opts, url):
    def sync_extract():
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            return ydl.extract_info(url, download=True)

    return await asyncio.get_event_loop().run_in_executor(thread_pool, sync_extract)


def get_random_string(length=7):
    characters = string.ascii_letters + string.digits
    return "".join(random.choice(characters) for _ in range(length))


def _write_temp_cookies(cookie_text):
    if not cookie_text:
        return None
    with tempfile.NamedTemporaryFile(delete=False, mode="w", suffix=".txt", encoding="utf-8") as tmp:
        tmp.write(cookie_text)
        return tmp.name


async def process_audio(client, event, url, cookie_text=None):
    actor_id = event.sender_id or event.chat_id
    temp_cookie_path = _write_temp_cookies(cookie_text)
    random_filename = f"audio_{abs(actor_id)}_{get_random_string(5)}"
    download_path = f"{random_filename}.mp3"

    ydl_opts = _fast_ydl_opts({
        "format": "bestaudio/best",
        "outtmpl": f"{random_filename}.%(ext)s",
        "cookiefile": temp_cookie_path,
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}],
        "quiet": True,
        "noplaylist": True,
    })

    progress_message = await event.reply("⏳ **Starting audio extraction...**")

    try:
        info_dict = await extract_audio_async(ydl_opts, url)
        title = info_dict.get("title", "Extracted Audio")

        await progress_message.edit("🔄 **Updating metadata...**")

        if os.path.exists(download_path):
            def edit_metadata():
                audio_file = MP3(download_path, ID3=ID3)
                try:
                    audio_file.add_tags()
                except Exception:
                    pass
                audio_file.tags["TIT2"] = TIT2(encoding=3, text=title)
                audio_file.tags["TPE1"] = TPE1(encoding=3, text=BOT_NAME)

                thumbnail_url = info_dict.get("thumbnail")
                if thumbnail_url:
                    thumb_path = os.path.join(tempfile.gettempdir(), f"thumb_{get_random_string()}.jpg")
                    try:
                        if d_thumbnail(thumbnail_url, thumb_path) and os.path.exists(thumb_path):
                            with open(thumb_path, "rb") as img:
                                audio_file.tags["APIC"] = APIC(
                                    encoding=3, mime="image/jpeg", type=3, desc="Cover", data=img.read()
                                )
                    finally:
                        if os.path.exists(thumb_path):
                            os.remove(thumb_path)
                audio_file.save()

            await asyncio.to_thread(edit_metadata)

            status_chat_id = event.chat_id
            target_chat_id, topic_id = await _resolve_ytdl_target(event)
            try:
                await progress_message.delete()
            except Exception:
                pass
            prog = await client.send_message(status_chat_id, "⬆️ **Starting upload...**")
            uploaded = await fast_upload(
                client,
                download_path,
                reply=prog,
                name=None,
                progress_bar_function=lambda done, total: progress_callback(done, total, status_chat_id),
            )
            await client.send_file(target_chat_id, uploaded, caption=f"**{title}**", reply_to=topic_id)
            try:
                await prog.delete()
            except Exception:
                pass
        else:
            await progress_message.edit("❌ **Audio file not found after extraction.**")
    except Exception as e:
        logger.exception("Error during audio extraction or upload")
        await event.reply(f"❌ **An error occurred:** `{e}`")
    finally:
        if os.path.exists(download_path):
            os.remove(download_path)
        if temp_cookie_path and os.path.exists(temp_cookie_path):
            os.remove(temp_cookie_path)


@client.on(events.NewMessage(pattern=r"^/adl(?:\s|$)"))
async def adl_handler(event):
    actor_id = event.sender_id or event.chat_id
    if actor_id in ongoing_downloads:
        await event.reply("You already have an ongoing download. Please wait until it completes.")
        return

    parts = (event.message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await event.reply("**Usage:** `/adl <link>`")
        return

    url = parts[1].strip()
    ongoing_downloads[actor_id] = True

    try:
        if "instagram.com" in url:
            await process_audio(client, event, url, cookie_text=INSTA_COOKIES)
        elif "youtube.com" in url or "youtu.be" in url:
            await process_audio(client, event, url, cookie_text=YT_COOKIES)
        else:
            await process_audio(client, event, url)
    except Exception as e:
        await event.reply(f"❌ **An error occurred:** `{e}`")
    finally:
        ongoing_downloads.pop(actor_id, None)


async def fetch_video_info(url, ydl_opts, progress_message, check_duration_and_size):
    def _extract():
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            return ydl.extract_info(url, download=False)

    info_dict = await asyncio.to_thread(_extract)

    if check_duration_and_size:
        duration = info_dict.get("duration", 0)
        if duration and duration > 3 * 3600:
            await progress_message.edit("❌ **Video is longer than 3 hours. Download aborted.**")
            return None

        estimated_size = info_dict.get("filesize_approx", 0)
        if estimated_size and estimated_size > 2 * 1024 * 1024 * 1024:
            await progress_message.edit("❌ **Video size is larger than 2GB. Aborting download.**")
            return None

    return info_dict


def download_video(url, ydl_opts):
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])


@client.on(events.NewMessage(pattern=r"^/dl(?:\s|$)"))
async def dl_handler(event):
    actor_id = event.sender_id or event.chat_id
    if actor_id in ongoing_downloads:
        await event.reply("You already have an ongoing download. Please wait until it completes.")
        return

    parts = (event.message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await event.reply("**Usage:** `/dl <link>`")
        return

    url = parts[1].strip()
    ongoing_downloads[actor_id] = True

    try:
        if "instagram.com" in url:
            await process_video(client, event, url, INSTA_COOKIES, check_duration_and_size=False)
        elif "youtube.com" in url or "youtu.be" in url:
            await process_video(client, event, url, YT_COOKIES, check_duration_and_size=True)
        else:
            await process_video(client, event, url, None, check_duration_and_size=False)
    except Exception as e:
        await event.reply(f"❌ **An error occurred:** `{e}`")
    finally:
        ongoing_downloads.pop(actor_id, None)


def progress_callback(done, total, user_id):
    if not total:
        return "⬆️ **Uploading...**"

    now = time.time()
    if user_id not in user_progress:
        user_progress[user_id] = {"previous_done": 0, "previous_time": now}

    user_data = user_progress[user_id]
    percent = (done / total) * 100
    completed_blocks = int(percent // 10)
    progress_bar_str = "♦" * completed_blocks + "◇" * (10 - completed_blocks)

    done_mb = done / (1024 * 1024)
    total_mb = total / (1024 * 1024)

    delta_bytes = done - user_data["previous_done"]
    elapsed_time = now - user_data["previous_time"]

    speed_bps = (delta_bytes / elapsed_time) if elapsed_time > 0 else 0
    speed_mbps = (speed_bps * 8) / (1024 * 1024)
    remaining_time_min = ((total - done) / speed_bps / 60) if speed_bps > 0 else 0

    user_data["previous_done"] = done
    user_data["previous_time"] = now

    return (
        f"╭──────────────────╮\n"
        f"│    **Uploading...**\n"
        f"├──────────────────\n"
        f"│ {progress_bar_str}\n"
        f"│ **Progress:** {percent:.2f}%\n"
        f"│ **Done:** {done_mb:.2f} MB / {total_mb:.2f} MB\n"
        f"│ **Speed:** {speed_mbps:.2f} Mbps\n"
        f"│ **ETA:** {remaining_time_min:.2f} min\n"
        f"╰──────────────────╯"
    )


async def process_video(client, event, url, cookie_text=None, check_duration_and_size=False):
    actor_id = event.sender_id or event.chat_id
    random_filename = f"vid_{get_random_string()}.mp4"
    download_path = os.path.abspath(random_filename)
    temp_cookie_path = _write_temp_cookies(cookie_text)
    thumbnail_file = None
    auto_thumb = None

    ydl_opts = _fast_ydl_opts({
        "outtmpl": download_path,
        "format": "best",
        "cookiefile": temp_cookie_path,
        "quiet": True,
        "noplaylist": True,
    })

    progress_message = await event.reply("⏳ **Starting video download...**")
    try:
        if check_duration_and_size:
            info_dict = await fetch_video_info(url, ydl_opts, progress_message, check_duration_and_size)
            if not info_dict:
                return
            await asyncio.to_thread(download_video, url, ydl_opts)
        else:
            info_dict = await extract_audio_async(ydl_opts, url)

        if not os.path.exists(download_path):
            await progress_message.edit("❌ **File not found after download.**")
            return

        title = info_dict.get("title", "Video")
        width = info_dict.get("width")
        height = info_dict.get("height")
        duration = int(info_dict.get("duration") or 0)
        if not (width and height and duration):
            k = await get_video_metadata(download_path)
            width = width or k["width"]
            height = height or k["height"]
            duration = duration or k["duration"]

        thumbnail_url = info_dict.get("thumbnail")
        thumb = None
        if thumbnail_url:
            thumbnail_file = os.path.join(tempfile.gettempdir(), f"{get_random_string()}.jpg")
            thumb = d_thumbnail(thumbnail_url, thumbnail_file)

        if not thumb:
            auto_thumb = await screenshot(download_path, duration, actor_id)
            thumb = auto_thumb

        status_chat_id = event.chat_id
        target_chat_id, topic_id = await _resolve_ytdl_target(event)
        max_single_size = int(1.95 * 1024 * 1024 * 1024)  # 1.95 GB

        try:
            await progress_message.delete()
        except Exception:
            pass
        if os.path.getsize(download_path) > max_single_size:
            await split_and_upload_file(app, target_chat_id, download_path, title)
        else:
            prog = await client.send_message(status_chat_id, "⬆️ **Starting upload...**")
            uploaded = await fast_upload(
                client,
                download_path,
                reply=prog,
                progress_bar_function=lambda done, total: progress_callback(done, total, status_chat_id),
            )
            await client.send_file(
                target_chat_id,
                uploaded,
                caption=f"**{title}**",
                reply_to=topic_id,
                attributes=[
                    DocumentAttributeVideo(
                        duration=duration,
                        w=width,
                        h=height,
                        supports_streaming=True,
                    )
                ],
                thumb=thumb if thumb else None,
            )
            try:
                await prog.delete()
            except Exception:
                pass
    except Exception as e:
        logger.exception("An error occurred during download or upload.")
        await event.reply(f"❌ **An error occurred:** `{e}`")
    finally:
        if os.path.exists(download_path):
            os.remove(download_path)
        if temp_cookie_path and os.path.exists(temp_cookie_path):
            os.remove(temp_cookie_path)
        if thumbnail_file and os.path.exists(thumbnail_file):
            os.remove(thumbnail_file)
        if auto_thumb and auto_thumb != f"{actor_id}.jpg" and os.path.exists(auto_thumb):
            os.remove(auto_thumb)


async def split_and_upload_file(app, sender, file_path, caption):
    if not os.path.exists(file_path):
        await app.send_message(sender, "❌ File not found!")
        return

    file_size = os.path.getsize(file_path)
    start = await app.send_message(sender, f"ℹ️ File size: {file_size / (1024 * 1024):.2f} MB — splitting into parts...")
    part_size = int(1.9 * 1024 * 1024 * 1024)

    part_number = 0
    async with aiofiles.open(file_path, mode="rb") as f:
        while True:
            chunk = await f.read(part_size)
            if not chunk:
                break

            base_name, file_ext = os.path.splitext(file_path)
            part_file = f"{base_name}.part{str(part_number).zfill(3)}{file_ext}"

            try:
                async with aiofiles.open(part_file, mode="wb") as part_f:
                    await part_f.write(chunk)

                edit = await app.send_message(sender, f"⬆️ Uploading part {part_number + 1}...")
                part_caption = f"{caption}\n\n**Part: {part_number + 1}**"
                await app.send_document(
                    sender,
                    document=part_file,
                    caption=part_caption,
                    progress=progress_bar,
                    progress_args=("**Uploading part...**", edit, time.time()),
                )
                await edit.delete()
            finally:
                if os.path.exists(part_file):
                    os.remove(part_file)

            part_number += 1

    await start.delete()


PROGRESS_BAR = """
│ **Completed:** {1} / {2}
│ **Percent:** {0}%
│ **Speed:** {3}/s
│ **ETA:** {4}
╰─────────────────────╯
"""


async def progress_bar(current: int, total: int, ud_type: str, message, start: float):
    if not total:
        return
    now = time.time()
    diff = now - start
    if round(diff % 10) == 0 or current == total:
        percentage = (current * 100) / total
        speed = current / diff if diff else 0
        elapsed_time = round(diff * 1000)
        time_to_completion = round((total - current) / speed) * 1000 if speed else 0
        estimated_total_time = elapsed_time + time_to_completion
        estimated_total_time_str = TimeFormatter(estimated_total_time)

        filled = math.floor(percentage / 10)
        progress = "♦" * filled + "◇" * (10 - filled)
        progress_text = progress + PROGRESS_BAR.format(
            round(percentage, 2),
            humanbytes(current),
            humanbytes(total),
            humanbytes(speed),
            estimated_total_time_str or "0s",
        )
        try:
            await message.edit(text=f"{ud_type}\n│ {progress_text}")
        except Exception:
            pass


def humanbytes(size: int) -> str:
    if not size:
        return "0 B"
    power = 2 ** 10
    units = ["B", "KB", "MB", "GB", "TB"]
    n = 0
    while size > power and n < len(units) - 1:
        size /= power
        n += 1
    return f"{round(size, 2)} {units[n]}"


def TimeFormatter(milliseconds: int) -> str:
    seconds, milliseconds = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds:
        parts.append(f"{seconds}s")
    if milliseconds:
        parts.append(f"{milliseconds}ms")
    return ", ".join(parts)
