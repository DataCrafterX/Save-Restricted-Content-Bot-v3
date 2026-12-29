# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

import inspect
import sys
from telethon import TelegramClient
from pyrogram import Client
from config import API_ID, API_HASH, BOT_TOKEN, STRING

client = None
app = None
userbot = None


def make_pyro_client(name, **kwargs):
    """Create a Pyrogram/pyrofork Client tuned for faster transfers on supported versions."""
    try:
        params = inspect.signature(Client.__init__).parameters
        accepts_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    except (TypeError, ValueError):
        params = {}
        accepts_kwargs = False

    tuned = dict(kwargs)
    defaults = {
        "workers": 8,
        "sleep_threshold": 30,
        "max_concurrent_transmissions": 10,
    }
    for key, value in defaults.items():
        if key not in tuned and (accepts_kwargs or key in params):
            tuned[key] = value
    return Client(name, **tuned)


def init_clients():
    global client, app, userbot
    if client is None:
        client = TelegramClient("telethonbot", API_ID, API_HASH)
    if app is None:
        app = make_pyro_client("pyrogrambot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
    if STRING and userbot is None:
        userbot = make_pyro_client("4gbbot", api_id=API_ID, api_hash=API_HASH, session_string=STRING)
    return client, app, userbot


# Initialize at import time only when credentials are already configured so plugins
# can attach decorators immediately; main.py calls validate_config() first.
if API_ID and API_HASH and BOT_TOKEN:
    init_clients()


def _check_crypto_speed():
    try:
        import tgcrypto  # noqa: F401
        print("Fast crypto enabled (tgcrypto OK).")
    except ImportError:
        print(
            "WARNING: tgcrypto is NOT installed! Downloads/uploads will be 5-10x slower. "
            "Run: pip install tgcrypto"
        )


async def start_client():
    _check_crypto_speed()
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
