# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

import asyncio
import json
import os
import re
import shutil
import tempfile
import time
from typing import Any, Dict, Optional

from pyrogram import filters
from pyrogram.errors import FloodWait
from config import API_ID, API_HASH, LOG_GROUP, MAX_BATCH_LIMIT, OWNER_ID, STRING
import shared_client
from shared_client import app as X, make_pyro_client
from plugins.settings import rename_file
from utils.custom_filters import login_in_progress
from utils.encrypt import dcs
from utils.func import (
    E,
    get_user_data,
    get_user_data_key,
    get_video_metadata,
    parse_target_chat,
    process_text_with_rules,
    screenshot,
    thumbnail,
    users_collection,
)

Z, P, UB, UC = {}, {}, {}, {}
RESOLVED_CHATS: Dict[tuple, Any] = {}
DIALOGS_LOADED: set = set()

ACTIVE_USERS: Dict[str, Any] = {}
ACTIVE_USERS_FILE = "active_users.json"


def _get_userbot():
    return shared_client.userbot if STRING else None


def _clean_utf8(text):
    """Convert UTF-16 surrogate pairs (e.g. from Pyrogram .markdown) into valid UTF-8 and drop lone surrogates."""
    if not text:
        return text
    return str(text).encode("utf-16", "surrogatepass").decode("utf-16", "ignore")


def _safe_markdown(text_obj):
    """Safely extract markdown text, falling back to plain text if Pyrogram's parser crashes on emojis/math fonts."""
    if not text_obj:
        return ""
    try:
        return _clean_utf8(text_obj.markdown)
    except Exception:
        return _clean_utf8(str(text_obj))


def sanitize(filename):
    filename = _clean_utf8(filename)
    return re.sub(r'[<>:"/\\|?*\']', "_", filename).strip(" .")[:255]


def load_active_users():
    try:
        if os.path.exists(ACTIVE_USERS_FILE):
            with open(ACTIVE_USERS_FILE, "r") as f:
                return json.load(f)
        return {}
    except Exception:
        return {}


async def save_active_users_to_file():
    try:
        with open(ACTIVE_USERS_FILE, "w") as f:
            json.dump(ACTIVE_USERS, f)
    except Exception as e:
        print(f"Error saving active users: {e}")


async def add_active_batch(user_id: int, batch_info: Dict[str, Any]):
    ACTIVE_USERS[str(user_id)] = batch_info
    await save_active_users_to_file()


def is_user_active(user_id: int) -> bool:
    return str(user_id) in ACTIVE_USERS


async def update_batch_progress(user_id: int, current: int, success: int):
    if str(user_id) in ACTIVE_USERS:
        ACTIVE_USERS[str(user_id)]["current"] = current
        ACTIVE_USERS[str(user_id)]["success"] = success
        await save_active_users_to_file()


async def request_batch_cancel(user_id: int):
    if str(user_id) in ACTIVE_USERS:
        ACTIVE_USERS[str(user_id)]["cancel_requested"] = True
        await save_active_users_to_file()
        return True
    return False


def should_cancel(user_id: int) -> bool:
    user_str = str(user_id)
    return user_str in ACTIVE_USERS and ACTIVE_USERS[user_str].get("cancel_requested", False)


async def remove_active_batch(user_id: int):
    if str(user_id) in ACTIVE_USERS:
        del ACTIVE_USERS[str(user_id)]
        await save_active_users_to_file()


# In-memory batch loops do not survive process restarts/Codespace stops,
# so clear any stale entries loaded from disk on startup.
_stale_tasks = load_active_users()
if _stale_tasks:
    print(f"Cleared {len(_stale_tasks)} stale interrupted batch task(s) from previous run.")
    try:
        os.remove(ACTIVE_USERS_FILE)
    except OSError:
        pass
ACTIVE_USERS = {}


async def upd_dlg(c):
    try:
        async for _ in c.get_dialogs(limit=100):
            pass
        return True
    except Exception as e:
        print(f"Failed to update dialogs: {e}")
        return False


def _is_bot_client(c):
    me = getattr(c, "me", None)
    return bool(getattr(me, "is_bot", False))


async def get_msg(c, u, i, d, lt):
    """Fetch message using bot client for public channels or user client for private/restricted chats."""
    try:
        if lt == "public":
            try:
                if str(i).lower().endswith("bot"):
                    if not u or _is_bot_client(u):
                        return None
                    xm = await u.get_messages(i, d)
                    return xm if xm and not getattr(xm, "empty", False) else None

                # Try fetching with the bot first (fastest for unrestricted public channels)
                xm = await c.get_messages(i, d)
                if xm and not getattr(xm, "empty", False):
                    return xm

                # Fallback to logged-in user client (for restricted public groups/channels)
                if u and not _is_bot_client(u):
                    cache_key = (id(u), str(i))
                    chat_id = RESOLVED_CHATS.get(cache_key)
                    if chat_id is None:
                        if cache_key not in DIALOGS_LOADED:
                            DIALOGS_LOADED.add(cache_key)
                            try:
                                await u.join_chat(i)
                            except Exception:
                                pass
                        chat = await u.get_chat(f"@{i}")
                        chat_id = chat.id
                        RESOLVED_CHATS[cache_key] = chat_id
                    xm = await u.get_messages(chat_id, d)
                    return xm if xm and not getattr(xm, "empty", False) else None
                return None
            except Exception as e:
                print(f"Error fetching public message: {e}")
                return None

        if u and not _is_bot_client(u):
            try:
                cache_key = (id(u), str(i))
                cached_chat = RESOLVED_CHATS.get(cache_key)
                if cached_chat is not None:
                    try:
                        result = await u.get_messages(cached_chat, d)
                        if result and not getattr(result, "empty", False):
                            return result
                    except Exception:
                        RESOLVED_CHATS.pop(cache_key, None)

                if str(i).startswith("-100"):
                    candidates = (i, f"-{str(i)[4:]}")
                elif str(i).isdigit():
                    candidates = (f"-100{i}", f"-{i}")
                else:
                    candidates = (i,)

                for candidate in candidates:
                    try:
                        result = await u.get_messages(candidate, d)
                        if result and not getattr(result, "empty", False):
                            RESOLVED_CHATS[cache_key] = candidate
                            return result
                    except Exception:
                        pass

                # Refresh dialogs only once per client if direct lookup missed
                if id(u) not in DIALOGS_LOADED:
                    await upd_dlg(u)
                    DIALOGS_LOADED.add(id(u))
                    for candidate in candidates:
                        try:
                            result = await u.get_messages(candidate, d)
                            if result and not getattr(result, "empty", False):
                                RESOLVED_CHATS[cache_key] = candidate
                                return result
                        except Exception:
                            pass

                return None
            except Exception as e:
                print(f"Private channel error: {e}")
                return None

        return None
    except Exception as e:
        print(f"Error fetching message: {e}")
        return None


def _get_actor_id(m):
    return m.from_user.id if m.from_user else m.chat.id


async def _get_session_owner(uid):
    """For anonymous channel/group posts (uid < 0), reuse OWNER_ID[0] or the sole logged-in local user."""
    if int(uid) > 0:
        return int(uid)
    if OWNER_ID:
        return OWNER_ID[0]
    sole_doc = await users_collection.find_one_with_session()
    if sole_doc:
        return int(sole_doc["user_id"])
    return int(uid)


async def get_ubot(uid):
    """Return user's custom bot if configured via /setbot, otherwise fall back to the main bot."""
    owner_uid = await _get_session_owner(uid)
    bt = await get_user_data_key(uid, "bot_token", None) or (
        await get_user_data_key(owner_uid, "bot_token", None) if owner_uid != uid else None
    )
    if not bt:
        return X
    cache_key = owner_uid if owner_uid in UB else uid
    if cache_key in UB:
        return UB[cache_key]
    try:
        bot = make_pyro_client(f"user_{owner_uid}", bot_token=bt, api_id=API_ID, api_hash=API_HASH)
        await bot.start()
        UB[owner_uid] = bot
        return bot
    except Exception as e:
        print(f"Error starting custom bot for user {owner_uid}: {e}; falling back to main bot.")
        return X


async def get_uclient(uid):
    """Return user's logged-in Pyrogram client if available, else global userbot, else bot."""
    owner_uid = await _get_session_owner(uid)
    if owner_uid in UC:
        return UC[owner_uid]
    ud = await get_user_data(owner_uid)
    enc_session = ud.get("session_string") if ud else None
    if enc_session:
        try:
            ss = dcs(enc_session)
            gg = make_pyro_client(
                f"{owner_uid}_client",
                api_id=API_ID,
                api_hash=API_HASH,
                device_model="PersonalBot",
                session_string=ss,
            )
            await gg.start()
            UC[owner_uid] = gg
            return gg
        except Exception as e:
            print(f"User client error: {e}")
    return _get_userbot() or UB.get(owner_uid) or X


async def prog(c, t, C, h, m, st):
    if not t:
        return
    now = time.monotonic()
    last_edit = P.get(m, 0.0)
    # Throttle edits to at most once every 4 seconds so API round-trips don't stall downloads/uploads
    if c < t and (now - last_edit) < 4.0:
        return
    P[m] = now
    p = c / t * 100
    c_mb = c / (1024 * 1024)
    t_mb = t / (1024 * 1024)
    filled = int(p / 10)
    bar = "🟢" * filled + "⚪" * (10 - filled)
    elapsed = time.time() - st
    speed = (c / elapsed / (1024 * 1024)) if elapsed > 0 else 0
    eta = time.strftime("%M:%S", time.gmtime((t - c) / (speed * 1024 * 1024))) if speed > 0 else "00:00"
    try:
        await C.edit_message_text(
            h,
            m,
            f"**Progress**\n\n{bar}\n\n"
            f"⚡ **Completed:** {c_mb:.2f} MB / {t_mb:.2f} MB\n"
            f"📊 **Done:** {p:.2f}%\n"
            f"🚀 **Speed:** {speed:.2f} MB/s\n"
            f"⏳ **ETA:** {eta}",
        )
    except Exception:
        pass
    if c >= t:
        P.pop(m, None)


async def _download_with_retry(downloader, m, dest_path, c, d, p_id, st):
    """Download media and retry once with a fresh message reference if Pyrogram returns a 0 B file."""
    target_msg = m
    msg_client = getattr(m, "_client", None)
    if msg_client is not None and msg_client is not downloader:
        try:
            refreshed = await downloader.get_messages(m.chat.id, m.id)
            if refreshed and not getattr(refreshed, "empty", False):
                target_msg = refreshed
        except Exception:
            pass

    for attempt in range(2):
        if attempt == 1:
            # Refresh file_reference before retrying a 0 B / missing download
            try:
                refreshed = await downloader.get_messages(m.chat.id, m.id)
                if refreshed and not getattr(refreshed, "empty", False):
                    target_msg = refreshed
            except Exception as e:
                print(f"Refresh before retry failed for msg {m.id}: {e}")
            await asyncio.sleep(1)

        if os.path.exists(dest_path):
            try:
                os.remove(dest_path)
            except Exception:
                pass

        try:
            f = await downloader.download_media(
                target_msg,
                file_name=dest_path,
                progress=prog,
                progress_args=(c, d, p_id, st),
            )
        except Exception as e:
            print(f"download_media error (attempt {attempt + 1}) for msg {m.id}: {e}")
            f = None

        if f and os.path.exists(f) and os.path.getsize(f) > 0:
            return f

        media_type = getattr(target_msg, "media", None)
        print(f"Attempt {attempt + 1} produced empty/missing file for msg {m.id} (media={media_type})")

    return None


async def process_msg(c, u, m, d, lt, uid, i):
    f = None
    th = None
    tmp_dir = None
    settings_uid = await _get_session_owner(uid) if int(d) < 0 else d
    custom_th = thumbnail(d) or thumbnail(settings_uid)
    try:
        # Inside a channel/group (d < 0), default upload target is that same channel/group.
        cfg_chat = await get_user_data_key(d, "chat_id", None)
        tcid, rtmid = parse_target_chat(cfg_chat, d)

        has_downloadable_media = any(
            (m.video, m.video_note, m.voice, m.audio, m.photo, m.document, m.animation, m.sticker)
        )

        if has_downloadable_media:
            orig_text = _safe_markdown(m.caption)
            proc_text = await process_text_with_rules(settings_uid, orig_text)
            user_cap = _clean_utf8(await get_user_data_key(settings_uid, "caption", ""))
            if proc_text and user_cap:
                ft = f"{proc_text}\n\n{user_cap}"
            elif user_cap:
                ft = user_cap
            else:
                ft = proc_text or None
            ft = _clean_utf8(ft) if ft else None

            # Fast path: server-side copy for unrestricted chats (0 bytes downloaded!)
            rename_tag = (await get_user_data_key(settings_uid, "rename_tag", "") or "").strip()
            has_word_rules = bool(
                await get_user_data_key(settings_uid, "delete_words", [])
                or await get_user_data_key(settings_uid, "replacement_words", {})
            )
            is_protected = bool(getattr(m.chat, "has_protected_content", False)) or bool(
                getattr(m, "has_protected_content", False)
            )
            if not is_protected and not custom_th and not rename_tag and not has_word_rules:
                copy_kwargs = {"reply_to_message_id": rtmid}
                # Only override caption when user actually set a custom caption; otherwise keep original verbatim.
                if user_cap:
                    copy_kwargs["caption"] = ft
                copy_client = c if lt == "public" else u
                if copy_client is not None:
                    try:
                        await copy_client.copy_message(tcid, m.chat.id, m.id, **copy_kwargs)
                        return "Copied (instant)."
                    except FloodWait as fw:
                        await asyncio.sleep(fw.value + 1)
                        await copy_client.copy_message(tcid, m.chat.id, m.id, **copy_kwargs)
                        return "Copied (instant)."
                    except Exception as e:
                        print(f"copy_message failed for msg {m.id}: {e}")
                        # Fall back to download/re-upload if copy fails
                        pass

            st = time.time()
            p = await c.send_message(d, "Downloading...")

            tmp_dir = tempfile.mkdtemp(prefix="tgdl_")
            c_name = f"{time.time()}"
            if m.video:
                c_name = sanitize(m.video.file_name or f"{time.time()}.mp4")
            elif m.animation:
                c_name = sanitize(m.animation.file_name or f"{time.time()}.mp4")
            elif m.audio:
                c_name = sanitize(m.audio.file_name or f"{time.time()}.mp3")
            elif m.document:
                c_name = sanitize(m.document.file_name) if m.document.file_name else f"{time.time()}"
            elif m.photo:
                c_name = f"{time.time()}.jpg"
            elif m.sticker:
                c_name = f"{time.time()}.webp"
            elif m.voice:
                c_name = f"{time.time()}.ogg"
            elif m.video_note:
                c_name = f"{time.time()}.mp4"

            dest_path = os.path.join(tmp_dir, c_name)
            downloader = u if (u and not _is_bot_client(u)) else (getattr(m, "_client", None) or c)
            f = await _download_with_retry(downloader, m, dest_path, c, d, p.id, st)
            if not f:
                await c.edit_message_text(
                    d,
                    p.id,
                    "Download failed (received 0 B file after retry). Check bot logs for details.",
                )
                return "Failed (0 B)."

            if (rename_tag or has_word_rules) and (
                (m.video and m.video.file_name)
                or (m.audio and m.audio.file_name)
                or (m.document and m.document.file_name)
            ):
                f = await rename_file(f, settings_uid, p)

            file_size_bytes = os.path.getsize(f) if os.path.exists(f) else 0
            if file_size_bytes <= 0:
                await c.edit_message_text(d, p.id, "Download failed (file size is 0 B).")
                return "Failed (0 B)."

            fsize_gb = file_size_bytes / (1024 * 1024 * 1024)
            th = custom_th
            userbot = _get_userbot()

            if fsize_gb > 2:
                if not (userbot and LOG_GROUP):
                    await c.edit_message_text(
                        d,
                        p.id,
                        "File is larger than 2GB. Set both STRING and LOG_GROUP in .env to upload >2GB files.",
                    )
                    return "Skipped (>2GB)."

                st = time.time()
                await c.edit_message_text(d, p.id, "File >2GB — uploading via premium session...")
                await upd_dlg(userbot)
                mtd = await get_video_metadata(f)
                dur, h, w = mtd["duration"], mtd["width"], mtd["height"]
                th = await screenshot(f, dur, d)

                send_funcs = {
                    "video": userbot.send_video,
                    "video_note": userbot.send_video_note,
                    "voice": userbot.send_voice,
                    "audio": userbot.send_audio,
                    "photo": userbot.send_photo,
                    "document": userbot.send_document,
                }

                for mtype, func in send_funcs.items():
                    if f.lower().endswith(".mp4"):
                        mtype = "video"
                    if getattr(m, mtype, None):
                        sent = await func(
                            LOG_GROUP,
                            f,
                            thumb=th if mtype == "video" else None,
                            duration=dur if mtype == "video" else None,
                            height=h if mtype == "video" else None,
                            width=w if mtype == "video" else None,
                            caption=ft if mtype not in ["video_note", "voice"] else None,
                            progress=prog,
                            progress_args=(c, d, p.id, st),
                        )
                        break
                else:
                    sent = await userbot.send_document(
                        LOG_GROUP,
                        f,
                        thumb=th,
                        caption=ft,
                        progress=prog,
                        progress_args=(c, d, p.id, st),
                    )

                await c.copy_message(tcid, LOG_GROUP, sent.id, reply_to_message_id=rtmid)
                await c.delete_messages(d, p.id)
                return "Done (Large file)."

            await c.edit_message_text(d, p.id, "Uploading...")
            st = time.time()

            video_extensions = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".3gp", ".ogv"}
            audio_extensions = {".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a", ".opus", ".aiff", ".ac3"}
            file_ext = os.path.splitext(f)[1].lower()

            try:
                if m.video or (m.document and file_ext in video_extensions):
                    if m.video and m.video.width and m.video.height and m.video.duration:
                        dur, h, w = m.video.duration, m.video.height, m.video.width
                    else:
                        mtd = await get_video_metadata(f)
                        dur, h, w = mtd["duration"], mtd["width"], mtd["height"]
                    th = await screenshot(f, dur, d)
                    await c.send_video(
                        tcid,
                        video=f,
                        caption=ft,
                        thumb=th,
                        width=w,
                        height=h,
                        duration=dur,
                        progress=prog,
                        progress_args=(c, d, p.id, st),
                        reply_to_message_id=rtmid,
                    )
                elif m.video_note:
                    await c.send_video_note(
                        tcid,
                        video_note=f,
                        progress=prog,
                        progress_args=(c, d, p.id, st),
                        reply_to_message_id=rtmid,
                    )
                elif m.voice:
                    await c.send_voice(
                        tcid,
                        f,
                        progress=prog,
                        progress_args=(c, d, p.id, st),
                        reply_to_message_id=rtmid,
                    )
                elif m.animation:
                    await c.send_animation(
                        tcid,
                        animation=f,
                        caption=ft,
                        progress=prog,
                        progress_args=(c, d, p.id, st),
                        reply_to_message_id=rtmid,
                    )
                elif m.sticker:
                    await c.send_sticker(tcid, f, reply_to_message_id=rtmid)
                elif m.audio or (m.document and file_ext in audio_extensions):
                    await c.send_audio(
                        tcid,
                        audio=f,
                        caption=ft,
                        thumb=th,
                        progress=prog,
                        progress_args=(c, d, p.id, st),
                        reply_to_message_id=rtmid,
                    )
                elif m.photo:
                    await c.send_photo(
                        tcid,
                        photo=f,
                        caption=ft,
                        progress=prog,
                        progress_args=(c, d, p.id, st),
                        reply_to_message_id=rtmid,
                    )
                else:
                    await c.send_document(
                        tcid,
                        document=f,
                        caption=ft,
                        thumb=th,
                        progress=prog,
                        progress_args=(c, d, p.id, st),
                        reply_to_message_id=rtmid,
                    )
            except Exception as e:
                await c.edit_message_text(d, p.id, f"Upload failed: {str(e)[:80]}")
                return "Failed."

            await c.delete_messages(d, p.id)
            return "Done."

        elif m.text:
            await c.send_message(tcid, text=_safe_markdown(m.text), reply_to_message_id=rtmid)
            return "Sent."
        return "Unsupported message type."
    except Exception as e:
        return f"Error: {str(e)[:80]}"
    finally:
        if tmp_dir and os.path.isdir(tmp_dir):
            shutil.rmtree(tmp_dir, ignore_errors=True)
        elif f and os.path.exists(f):
            try:
                os.remove(f)
            except Exception:
                pass
        if th and th != custom_th and os.path.exists(th):
            try:
                os.remove(th)
            except Exception:
                pass


async def _cleanup_status_if_channel(m, status_msg):
    """Keep channels clean by removing temporary command/status messages after success."""
    if m.chat.id < 0:
        for msg in (status_msg, m):
            try:
                await msg.delete()
            except Exception:
                pass


async def _run_single(m, uid, i, d, lt):
    pt = await m.reply_text("Processing...")
    ubot = await get_ubot(uid)
    uc = await get_uclient(uid)

    if is_user_active(uid):
        await pt.edit("Active task exists. Use /stop first.")
        Z.pop(uid, None)
        return

    try:
        msg = await get_msg(ubot, uc, i, d, lt)
        if msg:
            res = await process_msg(ubot, uc, msg, str(m.chat.id), lt, uid, i)
            if m.chat.id < 0 and ("Done" in res or "Sent" in res or "Copied" in res):
                await _cleanup_status_if_channel(m, pt)
            else:
                await pt.edit(f"1/1: {res}")
        else:
            await pt.edit(
                "Message not found. For private channels/groups, log in via DM with /login first."
            )
    except FloodWait as fw:
        await asyncio.sleep(fw.value + 1)
        await pt.edit(f"Rate limited by Telegram. Waited {fw.value}s — please retry.")
    except Exception as e:
        await pt.edit(f"Error: {str(e)[:80]}")
    finally:
        Z.pop(uid, None)


async def _run_batch(m, uid, i, sid, n, lt):
    success = 0
    empty = 0
    failed = 0
    last_note = "Starting..."
    last_status_edit = 0.0
    pt = await m.reply_text("Processing batch...")
    ubot = await get_ubot(uid)
    uc = await get_uclient(uid)

    if is_user_active(uid):
        await pt.edit("Active task exists. Use /stop first.")
        Z.pop(uid, None)
        return

    await add_active_batch(
        uid,
        {
            "total": n,
            "current": 0,
            "success": 0,
            "cancel_requested": False,
            "progress_message_id": pt.id,
        },
    )

    async def _update_status(curr_idx, mid_val, force=False):
        nonlocal last_status_edit
        now = time.monotonic()
        if not force and (now - last_status_edit) < 3.5:
            return
        last_status_edit = now
        try:
            await pt.edit(
                f"⏳ **Batch {curr_idx}/{n}** (msg `#{mid_val}`)\n"
                f"✅ Saved: `{success}` | ⏭ Empty: `{empty}` | ⚠️ Failed: `{failed}`\n"
                f"ℹ️ {last_note}"
            )
        except Exception:
            pass

    last_idx = -1
    try:
        for j in range(n):
            if should_cancel(uid):
                await pt.edit(
                    f"Cancelled at {j}/{n}.\n"
                    f"✅ Saved: `{success}` | ⏭ Empty: `{empty}` | ⚠️ Failed: `{failed}`"
                )
                break

            last_idx = j
            await update_batch_progress(uid, j, success)
            mid = int(sid) + j
            res = ""
            msg = None

            try:
                msg = await get_msg(ubot, uc, i, mid, lt)
                if msg:
                    res = await process_msg(ubot, uc, msg, str(m.chat.id), lt, uid, i)
                    if "Done" in res or "Sent" in res or "Copied" in res:
                        success += 1
                        last_note = res
                    else:
                        failed += 1
                        last_note = f"msg #{mid}: {res}"
                        print(f"Batch msg #{mid} skipped/failed: {res}")
                else:
                    empty += 1
                    last_note = f"msg #{mid}: empty/deleted"
            except FloodWait as fw:
                failed += 1
                last_note = f"FloodWait {fw.value}s at msg #{mid}"
                await _update_status(j + 1, mid, force=True)
                await asyncio.sleep(fw.value + 1)
            except Exception as e:
                failed += 1
                last_note = f"msg #{mid}: {str(e)[:50]}"
                print(f"Batch error at msg #{mid}: {e}")

            await _update_status(j + 1, mid)

            if j + 1 < n:
                if msg is None:
                    delay = 0.15
                elif "Copied" in res or "Sent" in res:
                    delay = 0.5
                else:
                    delay = 1.5
                await asyncio.sleep(delay)

        if last_idx + 1 == n:
            if m.chat.id < 0 and success > 0 and failed == 0 and empty == 0:
                await _cleanup_status_if_channel(m, pt)
            else:
                await pt.edit(
                    f"Batch completed ✅\n"
                    f"✅ Saved: `{success}/{n}` | ⏭ Empty: `{empty}` | ⚠️ Failed: `{failed}`\n"
                    f"ℹ️ {last_note}"
                )
    finally:
        await remove_active_batch(uid)
        Z.pop(uid, None)


@X.on_message(filters.command(["batch", "single"]))
async def process_cmd(c, m):
    uid = _get_actor_id(m)
    cmd = m.command[0]
    args = m.command[1:]

    if is_user_active(uid):
        await m.reply_text("You already have an active task. Use /stop to cancel it.")
        return

    # One-line mode (super handy inside channels):
    #   /single https://t.me/channel/123
    #   /batch https://t.me/channel/123 10
    if cmd == "single" and len(args) >= 1:
        i, d, lt = E(args[0])
        if not i or not d:
            await m.reply_text("Invalid link format. Example: `/single https://t.me/channel/123`")
            return
        await _run_single(m, uid, i, d, lt)
        return

    if cmd == "batch" and len(args) >= 2:
        i, sid, lt = E(args[0])
        if not i or not sid:
            await m.reply_text("Invalid link format. Example: `/batch https://t.me/channel/123 10`")
            return
        if not args[1].isdigit():
            await m.reply_text(f"Invalid count. Example: `/batch {args[0]} 10` (1 to {MAX_BATCH_LIMIT})")
            return
        count = int(args[1])
        if count <= 0 or count > MAX_BATCH_LIMIT:
            await m.reply_text(f"Please enter a number between 1 and {MAX_BATCH_LIMIT}.")
            return
        await _run_batch(m, uid, i, sid, count, lt)
        return

    if cmd == "batch" and len(args) == 1:
        i, sid, lt = E(args[0])
        if not i or not sid:
            await m.reply_text("Invalid link format. Example: `/batch https://t.me/channel/123 10`")
            return
        Z[uid] = {"step": "count", "cid": i, "sid": sid, "lt": lt}
        await m.reply_text(f"How many messages to save? (1 to {MAX_BATCH_LIMIT})")
        return

    Z[uid] = {"step": "start" if cmd == "batch" else "start_single"}
    await m.reply_text(
        "Send the starting Telegram post link (or use `/batch <link> <count>`)."
        if cmd == "batch"
        else "Send the Telegram post link to save (or use `/single <link>`)."
    )


@X.on_message(filters.command(["cancel", "stop"]) & ~login_in_progress)
async def cancel_cmd(c, m):
    uid = _get_actor_id(m)
    Z.pop(uid, None)
    if is_user_active(uid):
        if await request_batch_cancel(uid):
            await m.reply_text("Cancellation requested. The batch will stop after the current item completes.")
        else:
            await m.reply_text("Failed to request cancellation. Please try again.")
    else:
        await m.reply_text("No active batch process found.")


@X.on_message(
    filters.text
    & (filters.private | filters.channel | filters.group)
    & ~login_in_progress
    & ~filters.command([
        "start", "help", "id", "batch", "single", "cancel", "stop",
        "login", "logout", "set", "setbot", "rembot", "settings", "status", "dl", "adl",
    ])
)
async def text_handler(c, m):
    if not m.text:
        return
    uid = _get_actor_id(m)
    if uid not in Z:
        return

    s = Z[uid].get("step")

    if s == "start":
        i, d, lt = E(m.text)
        if not i or not d:
            await m.reply_text("Invalid link format. Example: `https://t.me/channel/123` or `https://t.me/c/123456/78`")
            Z.pop(uid, None)
            return
        Z[uid].update({"step": "count", "cid": i, "sid": d, "lt": lt})
        await m.reply_text(f"How many messages to save? (1 to {MAX_BATCH_LIMIT})")

    elif s == "start_single":
        i, d, lt = E(m.text)
        if not i or not d:
            await m.reply_text("Invalid link format. Example: `https://t.me/channel/123` or `https://t.me/c/123456/78`")
            Z.pop(uid, None)
            return
        await _run_single(m, uid, i, d, lt)

    elif s == "count":
        if not m.text.strip().isdigit():
            await m.reply_text("Please enter a valid number.")
            return

        count = int(m.text.strip())
        if count <= 0 or count > MAX_BATCH_LIMIT:
            await m.reply_text(f"Please enter a number between 1 and {MAX_BATCH_LIMIT}.")
            return

        i, sid, lt = Z[uid]["cid"], Z[uid]["sid"], Z[uid]["lt"]
        await _run_batch(m, uid, i, sid, count, lt)
