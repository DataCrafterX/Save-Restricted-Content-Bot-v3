# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

import sys
from telethon import TelegramClient
from pyrogram import Client
from config import API_ID, API_HASH, BOT_TOKEN, STRING

client = None
app = None
userbot = None


def init_clients():
    global client, app, userbot
    if client is None:
        client = TelegramClient("telethonbot", API_ID, API_HASH)
    if app is None:
        app = Client("pyrogrambot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
    if STRING and userbot is None:
        userbot = Client("4gbbot", api_id=API_ID, api_hash=API_HASH, session_string=STRING)
    return client, app, userbot


# Initialize at import time only when credentials are already configured so plugins
# can attach decorators immediately; main.py calls validate_config() first.
if API_ID and API_HASH and BOT_TOKEN:
    init_clients()


async def start_client():
    init_clients()
    if not client.is_connected():
        await client.start(bot_token=BOT_TOKEN)
        print("Telethon client started...")
    if STRING and userbot is not None:
        try:
            await userbot.start()
            print("Userbot started...")
        except Exception as e:
            print(f"Invalid or expired STRING session: {e}")
            sys.exit(1)
    await app.start()
    print("Pyrogram client started...")
    return client, app, userbot
