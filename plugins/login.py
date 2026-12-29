# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

import asyncio
import logging
import os

from pyrogram import Client, filters
from pyrogram.errors import (
    BadRequest,
    MessageNotModified,
    PhoneCodeExpired,
    PhoneCodeInvalid,
    SessionPasswordNeeded,
)
from config import API_HASH, API_ID, BOT_NAME
from plugins.batch import UB, UC
from shared_client import app as bot
from utils.custom_filters import get_user_step, login_in_progress, set_user_step
from utils.encrypt import dcs, ecs
from utils.func import (
    get_user_data,
    remove_user_bot,
    remove_user_session,
    save_user_bot,
    save_user_session,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

STEP_PHONE = 1
STEP_CODE = 2
STEP_PASSWORD = 3
login_cache = {}


async def _safe_delete(message, delay=0):
    try:
        if delay:
            await asyncio.sleep(delay)
        await message.delete()
    except Exception:
        pass


async def edit_message_safely(message, text):
    try:
        await message.edit(text)
    except MessageNotModified:
        pass
    except Exception as e:
        logger.error(f"Error editing message: {e}")


from pyrogram.enums import ChatType


@bot.on_message(filters.command("login"))
async def login_command(client, message):
    if not message.from_user or message.chat.type != ChatType.PRIVATE:
        await message.reply_text("🔒 For security, please use `/login` in my private DM.")
        return
    user_id = message.from_user.id
    set_user_step(user_id, STEP_PHONE)
    login_cache.pop(user_id, None)
    await _safe_delete(message)
    status_msg = await message.reply(
        "Please send your phone number with country code.\n"
        "Example: `+919876543210`\n\n"
        "Send `/cancel` anytime to abort."
    )
    login_cache[user_id] = {"status_msg": status_msg}


@bot.on_message(filters.command("setbot"))
async def set_bot_token(C, m):
    if not m.from_user or m.chat.type != ChatType.PRIVATE:
        await m.reply_text("🔒 For security, please use `/setbot` in my private DM.")
        return
    user_id = m.from_user.id
    args = m.text.split(" ", 1)
    if user_id in UB:
        try:
            await UB[user_id].stop()
        except Exception as e:
            logger.warning(f"Error stopping old bot for user {user_id}: {e}")
        UB.pop(user_id, None)
        if os.path.exists(f"user_{user_id}.session"):
            try:
                os.remove(f"user_{user_id}.session")
            except Exception:
                pass

    if len(args) < 2:
        await m.reply_text("⚠️ Please provide a bot token. Usage: `/setbot <token>`", quote=True)
        return

    bot_token = args[1].strip()
    await save_user_bot(user_id, bot_token)
    await _safe_delete(m)
    await m.reply_text("✅ Custom bot token saved successfully.")


@bot.on_message(filters.command("rembot"))
async def rem_bot_token(C, m):
    if not m.from_user or m.chat.type != ChatType.PRIVATE:
        await m.reply_text("🔒 Please use `/rembot` in my private DM.")
        return
    user_id = m.from_user.id
    if user_id in UB:
        try:
            await UB[user_id].stop()
        except Exception as e:
            logger.warning(f"Error stopping old bot for user {user_id}: {e}")
        UB.pop(user_id, None)
        if os.path.exists(f"user_{user_id}.session"):
            try:
                os.remove(f"user_{user_id}.session")
            except Exception:
                pass
    await remove_user_bot(user_id)
    await m.reply_text("✅ Custom bot token removed. Now using the main bot.", quote=True)


@bot.on_message(
    login_in_progress
    & filters.text
    & filters.private
    & ~filters.command([
        "start", "help", "batch", "single", "cancel", "stop",
        "login", "logout", "set", "setbot", "rembot", "settings", "status", "dl", "adl",
    ])
)
async def handle_login_steps(client, message):
    user_id = message.from_user.id
    text = message.text.strip()
    step = get_user_step(user_id)
    await _safe_delete(message)

    status_msg = login_cache.get(user_id, {}).get("status_msg")
    if not status_msg:
        status_msg = await message.reply("Processing...")
        login_cache.setdefault(user_id, {})["status_msg"] = status_msg

    try:
        if step == STEP_PHONE:
            if not text.startswith("+"):
                await edit_message_safely(
                    status_msg,
                    "❌ Please provide a valid phone number starting with `+` (country code).",
                )
                return
            await edit_message_safely(status_msg, "🔄 Processing phone number...")
            temp_client = Client(
                f"temp_{user_id}",
                api_id=API_ID,
                api_hash=API_HASH,
                device_model=BOT_NAME,
                in_memory=True,
            )
            try:
                await temp_client.connect()
                sent_code = await temp_client.send_code(text)
                login_cache[user_id]["phone"] = text
                login_cache[user_id]["phone_code_hash"] = sent_code.phone_code_hash
                login_cache[user_id]["temp_client"] = temp_client
                set_user_step(user_id, STEP_CODE)
                await edit_message_safely(
                    status_msg,
                    "✅ Verification code sent to your Telegram account.\n\n"
                    "Enter the code separated by spaces (example: `1 2 3 4 5`):",
                )
            except BadRequest as e:
                await edit_message_safely(status_msg, f"❌ Error: {e}\nPlease try again with /login.")
                await temp_client.disconnect()
                set_user_step(user_id, None)

        elif step == STEP_CODE:
            code = text.replace(" ", "")
            phone = login_cache[user_id]["phone"]
            phone_code_hash = login_cache[user_id]["phone_code_hash"]
            temp_client = login_cache[user_id]["temp_client"]
            try:
                await edit_message_safely(status_msg, "🔄 Verifying code...")
                await temp_client.sign_in(phone, phone_code_hash, code)
                session_string = await temp_client.export_session_string()
                encrypted_session = ecs(session_string)
                await save_user_session(user_id, encrypted_session)
                await temp_client.disconnect()
                login_cache.pop(user_id, None)
                UC.pop(user_id, None)
                set_user_step(user_id, None)
                await edit_message_safely(status_msg, "✅ Logged in successfully!")
            except SessionPasswordNeeded:
                set_user_step(user_id, STEP_PASSWORD)
                await edit_message_safely(
                    status_msg,
                    "🔒 Two-step verification is enabled.\nPlease enter your 2FA password:",
                )
            except (PhoneCodeInvalid, PhoneCodeExpired) as e:
                await edit_message_safely(status_msg, f"❌ {e}. Please try again with /login.")
                await temp_client.disconnect()
                login_cache.pop(user_id, None)
                set_user_step(user_id, None)

        elif step == STEP_PASSWORD:
            temp_client = login_cache[user_id]["temp_client"]
            try:
                await edit_message_safely(status_msg, "🔄 Verifying password...")
                await temp_client.check_password(text)
                session_string = await temp_client.export_session_string()
                encrypted_session = ecs(session_string)
                await save_user_session(user_id, encrypted_session)
                await temp_client.disconnect()
                login_cache.pop(user_id, None)
                UC.pop(user_id, None)
                set_user_step(user_id, None)
                await edit_message_safely(status_msg, "✅ Logged in successfully!")
            except BadRequest as e:
                await edit_message_safely(status_msg, f"❌ Incorrect password: {e}\nPlease try again:")

    except Exception as e:
        logger.error(f"Error in login flow: {e}")
        await edit_message_safely(status_msg, f"❌ An error occurred: {e}\nPlease try again with /login.")
        if user_id in login_cache and "temp_client" in login_cache[user_id]:
            try:
                await login_cache[user_id]["temp_client"].disconnect()
            except Exception:
                pass
        login_cache.pop(user_id, None)
        set_user_step(user_id, None)


@bot.on_message(login_in_progress & filters.command("cancel"))
async def cancel_command(client, message):
    user_id = message.from_user.id
    if get_user_step(user_id):
        await _safe_delete(message)
        status_msg = login_cache.get(user_id, {}).get("status_msg")
        if user_id in login_cache and "temp_client" in login_cache[user_id]:
            try:
                await login_cache[user_id]["temp_client"].disconnect()
            except Exception:
                pass
        login_cache.pop(user_id, None)
        set_user_step(user_id, None)
        if status_msg:
            await edit_message_safely(status_msg, "✅ Login process cancelled. Use /login to start again.")
        else:
            temp_msg = await message.reply("✅ Login process cancelled. Use /login to start again.")
            await _safe_delete(temp_msg, delay=5)


@bot.on_message(filters.command("logout"))
async def logout_command(client, message):
    if not message.from_user or message.chat.type != ChatType.PRIVATE:
        await message.reply_text("🔒 Please use `/logout` in my private DM.")
        return
    user_id = message.from_user.id
    await _safe_delete(message)
    status_msg = await message.reply("🔄 Processing logout request...")
    try:
        session_data = await get_user_data(user_id)
        if not session_data or "session_string" not in session_data:
            await edit_message_safely(status_msg, "❌ No active session found for your account.")
            return

        session_string = dcs(session_data["session_string"])
        temp_client = Client(
            f"temp_logout_{user_id}",
            api_id=API_ID,
            api_hash=API_HASH,
            session_string=session_string,
            in_memory=True,
        )
        try:
            await temp_client.connect()
            await temp_client.log_out()
        except Exception as e:
            logger.error(f"Error terminating session: {e}")
        finally:
            try:
                await temp_client.disconnect()
            except Exception:
                pass

        await remove_user_session(user_id)
        UC.pop(user_id, None)
        if os.path.exists(f"{user_id}_client.session"):
            try:
                os.remove(f"{user_id}_client.session")
            except Exception:
                pass
        await edit_message_safely(status_msg, "✅ Logged out successfully!")
    except Exception as e:
        logger.error(f"Error in logout command: {e}")
        try:
            await remove_user_session(user_id)
        except Exception:
            pass
        UC.pop(user_id, None)
        await edit_message_safely(status_msg, f"❌ An error occurred during logout: {e}")
