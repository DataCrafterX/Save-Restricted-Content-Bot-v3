# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

from telethon import events
from shared_client import client as bot_client
from utils.func import is_private_chat, get_user_data


@bot_client.on(events.NewMessage(pattern="/status"))
async def status_handler(event):
    if not await is_private_chat(event):
        await event.respond("This command can only be used in private chats for security reasons.")
        return

    user_id = event.sender_id
    user_data = await get_user_data(user_id) or {}

    session_active = bool(user_data.get("session_string"))
    bot_active = bool(user_data.get("bot_token"))
    target_chat = user_data.get("chat_id") or "This chat (default)"

    await event.respond(
        "**Your current status:**\n\n"
        f"**Login Status:** {'✅ Active' if session_active else '❌ Inactive (use /login)'}\n"
        f"**Custom Bot:** {'✅ Configured' if bot_active else 'ℹ️ Using main bot (optional: /setbot)'}\n"
        f"**Upload Target:** `{target_chat}`"
    )