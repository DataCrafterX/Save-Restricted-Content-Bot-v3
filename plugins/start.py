# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

from pyrogram import filters
from pyrogram.types import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup
from config import BOT_NAME, OWNER_ID
from shared_client import app


help_pages = [
    (
        f"📝 **{BOT_NAME} — Commands (1/2)**\n\n"
        "1. **/start**\n"
        "> Start the bot and view quick instructions\n\n"
        "2. **/single**\n"
        "> Save a single Telegram post (public or private)\n\n"
        "3. **/batch**\n"
        "> Save multiple posts in bulk from a starting link\n\n"
        "4. **/login**\n"
        "> Log in with your Telegram account (required for private channels/groups)\n\n"
        "5. **/logout**\n"
        "> Log out and remove your saved session\n\n"
        "6. **/dl <link>**\n"
        "> Download video from YouTube, Instagram, and other yt-dlp supported sites\n\n"
        "7. **/adl <link>**\n"
        "> Download audio (MP3) from YouTube, Instagram, and other yt-dlp supported sites\n"
    ),
    (
        f"📝 **{BOT_NAME} — Commands (2/2)**\n\n"
        "8. **/settings**\n"
        "> Configure upload target chat/topic, caption, rename tag, word replace/remove, thumbnail, or session login\n\n"
        "9. **/status**\n"
        "> Check your login status, custom bot, and upload target\n\n"
        "10. **/setbot <token>**\n"
        "> (Optional) Use a separate bot token for uploading files\n\n"
        "11. **/rembot**\n"
        "> Remove your custom bot token and switch back to the main bot\n\n"
        "12. **/cancel** or **/stop**\n"
        "> Cancel an active login, settings, or batch operation\n\n"
        "13. **/set**\n"
        "> Configure the bot's command menu in Telegram\n"
    ),
]


def _help_keyboard(page_number):
    buttons = []
    if page_number > 0:
        buttons.append(InlineKeyboardButton("◀️ Previous", callback_data=f"help_prev_{page_number}"))
    if page_number < len(help_pages) - 1:
        buttons.append(InlineKeyboardButton("Next ▶️", callback_data=f"help_next_{page_number}"))
    return InlineKeyboardMarkup([buttons]) if buttons else None


@app.on_message(filters.command("start"))
async def start_handler(client, message):
    welcome_text = (
        f"👋 **Welcome to {BOT_NAME}!**\n\n"
        "I can help you save posts from Telegram channels and groups (even where forwarding is restricted), "
        "and download videos/audio from YouTube, Instagram, and other supported sites.\n\n"
        "**Quick Start:**\n"
        "• Use `/login` if you want to save from private channels or groups.\n"
        "• Send `/single` for one post or `/batch` for multiple posts.\n"
        "• Send `/dl <url>` for videos or `/adl <url>` for audio.\n"
        "• Send `/settings` to customize captions, thumbnails, rename tags, or target chat.\n\n"
        "Send `/help` to see all available commands."
    )
    buttons = InlineKeyboardMarkup(
        [[InlineKeyboardButton("📖 Help & Commands", callback_data="help_open_0")]]
    )
    await message.reply_text(welcome_text, reply_markup=buttons)


@app.on_message(filters.command("set"))
async def set_commands(_, message):
    if OWNER_ID and message.from_user.id not in OWNER_ID:
        await message.reply("You are not authorized to use this command.")
        return

    await app.set_bot_commands([
        BotCommand("start", "Start the bot"),
        BotCommand("single", "Save a single post"),
        BotCommand("batch", "Save posts in bulk"),
        BotCommand("login", "Log in for private channels"),
        BotCommand("logout", "Log out and remove session"),
        BotCommand("dl", "Download video from URL"),
        BotCommand("adl", "Download audio (MP3) from URL"),
        BotCommand("settings", "Customize upload settings"),
        BotCommand("status", "Check your current status"),
        BotCommand("setbot", "Add optional custom bot"),
        BotCommand("rembot", "Remove custom bot"),
        BotCommand("help", "View all commands"),
        BotCommand("cancel", "Cancel ongoing process"),
        BotCommand("stop", "Stop active batch"),
    ])

    await message.reply("✅ Bot commands configured successfully!")


@app.on_message(filters.command("help"))
async def help_command(_, message):
    await message.reply_text(help_pages[0], reply_markup=_help_keyboard(0))


@app.on_callback_query(filters.regex(r"^help_(open|prev|next)_(\d+)$"))
async def on_help_navigation(_, callback_query):
    action, page_str = callback_query.data.split("_")[1], callback_query.data.split("_")[2]
    page_number = int(page_str)

    if action == "prev":
        page_number -= 1
    elif action == "next":
        page_number += 1

    if 0 <= page_number < len(help_pages):
        await callback_query.message.edit_text(
            help_pages[page_number],
            reply_markup=_help_keyboard(page_number),
        )
    await callback_query.answer()
