# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

import os
import random
import re
import string
from telethon import Button, events
from shared_client import client as gf
from utils.encrypt import ecs
from utils.func import get_user_data_key, save_user_data, users_collection

VIDEO_EXTENSIONS = {
    "mp4", "mkv", "avi", "mov", "wmv", "flv", "webm",
    "mpeg", "mpg", "3gp",
}
MESS = "Customize settings for your saved files:"

active_conversations = {}


@gf.on(events.NewMessage(incoming=True, pattern="/settings"))
async def settings_command(event):
    if not event.is_private:
        await event.respond("Please configure `/settings` in my private DM.")
        return
    await send_settings_message(event.chat_id, event.sender_id)


async def send_settings_message(chat_id, user_id):
    buttons = [
        [
            Button.inline("📝 Set Chat ID", b"setchat"),
            Button.inline("🏷️ Set Rename Tag", b"setrename"),
        ],
        [
            Button.inline("📋 Set Caption", b"setcaption"),
            Button.inline("🔄 Replace Words", b"setreplacement"),
        ],
        [
            Button.inline("🗑️ Remove Words", b"delete"),
            Button.inline("🔄 Reset Settings", b"reset"),
        ],
        [
            Button.inline("🔑 Session Login", b"addsession"),
            Button.inline("🚪 Logout", b"logout"),
        ],
        [
            Button.inline("🖼️ Set Thumbnail", b"setthumb"),
            Button.inline("❌ Remove Thumbnail", b"remthumb"),
        ],
    ]
    await gf.send_message(chat_id, MESS, buttons=buttons)


@gf.on(events.CallbackQuery)
async def callback_query_handler(event):
    if not event.is_private or event.sender_id is None:
        await event.answer("Please use /settings in private DM.", alert=True)
        return
    user_id = event.sender_id

    callback_actions = {
        b"setchat": {
            "type": "setchat",
            "message": (
                "Send me the target chat ID (with `-100` prefix for channels/groups):\n"
                "• Note: Make sure the bot is admin in that chat.\n"
                "• For a specific topic in a forum group, send `-100CHANNELID/TOPIC_ID`."
            ),
        },
        b"setrename": {
            "type": "setrename",
            "message": "Send me the rename tag to append to filenames:",
        },
        b"setcaption": {
            "type": "setcaption",
            "message": "Send me the custom caption:",
        },
        b"setreplacement": {
            "type": "setreplacement",
            "message": "Send replacement words in the format: `'WORD(s)' 'REPLACEWORD'`",
        },
        b"addsession": {
            "type": "addsession",
            "message": "Send your Pyrogram V2 session string (it will be stored encrypted):",
        },
        b"delete": {
            "type": "deleteword",
            "message": "Send words separated by space to delete from captions/filenames:",
        },
        b"setthumb": {
            "type": "setthumb",
            "message": "Send the photo you want to set as your custom thumbnail:",
        },
    }

    if event.data in callback_actions:
        action = callback_actions[event.data]
        await start_conversation(event, user_id, action["type"], action["message"])
        await event.answer()
    elif event.data == b"logout":
        result = await users_collection.update_one(
            {"user_id": user_id},
            {"$unset": {"session_string": ""}},
        )
        if result.modified_count > 0:
            await event.respond("✅ Logged out and removed session string.")
        else:
            await event.respond("You are not logged in.")
        await event.answer()
    elif event.data == b"reset":
        try:
            await users_collection.update_one(
                {"user_id": user_id},
                {
                    "$unset": {
                        "delete_words": "",
                        "replacement_words": "",
                        "rename_tag": "",
                        "caption": "",
                        "chat_id": "",
                    }
                },
            )
            thumbnail_path = f"{user_id}.jpg"
            if os.path.exists(thumbnail_path):
                os.remove(thumbnail_path)
            await event.respond("✅ All settings reset. Use /logout to clear your login session.")
        except Exception as e:
            await event.respond(f"❌ Error resetting settings: {e}")
        await event.answer()
    elif event.data == b"remthumb":
        thumb_path = f"{user_id}.jpg"
        if os.path.exists(thumb_path):
            os.remove(thumb_path)
            await event.respond("✅ Thumbnail removed successfully!")
        else:
            await event.respond("No thumbnail found to remove.")
        await event.answer()


async def start_conversation(event, user_id, conv_type, prompt_message):
    if user_id in active_conversations:
        await event.respond("Previous prompt cancelled. Starting new one.")
    msg = await event.respond(f"{prompt_message}\n\n(Send /cancel to cancel.)")
    active_conversations[user_id] = {"type": conv_type, "message_id": msg.id}


@gf.on(events.NewMessage(pattern="/cancel"))
async def cancel_conversation(event):
    user_id = event.sender_id
    if user_id in active_conversations:
        del active_conversations[user_id]
        await event.respond("✅ Settings prompt cancelled.")


@gf.on(events.NewMessage())
async def handle_conversation_input(event):
    user_id = event.sender_id
    if user_id not in active_conversations or (event.message.text or "").startswith("/"):
        return

    conv_type = active_conversations[user_id]["type"]
    handlers = {
        "setchat": handle_setchat,
        "setrename": handle_setrename,
        "setcaption": handle_setcaption,
        "setreplacement": handle_setreplacement,
        "addsession": handle_addsession,
        "deleteword": handle_deleteword,
        "setthumb": handle_setthumb,
    }

    if conv_type in handlers:
        await handlers[conv_type](event, user_id)

    active_conversations.pop(user_id, None)


async def handle_setchat(event, user_id):
    try:
        chat_id = (event.text or "").strip()
        if not chat_id:
            await event.respond("❌ Invalid chat ID.")
            return
        await save_user_data(user_id, "chat_id", chat_id)
        await event.respond("✅ Chat ID set successfully!")
    except Exception as e:
        await event.respond(f"❌ Error setting chat ID: {e}")


async def handle_setrename(event, user_id):
    rename_tag = (event.text or "").strip()
    await save_user_data(user_id, "rename_tag", rename_tag)
    await event.respond(f"✅ Rename tag set to: `{rename_tag}`")


async def handle_setcaption(event, user_id):
    await save_user_data(user_id, "caption", event.text or "")
    await event.respond("✅ Caption set successfully!")


async def handle_setreplacement(event, user_id):
    match = re.match(r"^'(.+)' '(.+)'$", (event.text or "").strip())
    if not match:
        await event.respond("❌ Invalid format. Usage: `'WORD(s)' 'REPLACEWORD'`")
        return

    word, replace_word = match.groups()
    delete_words = await get_user_data_key(user_id, "delete_words", [])
    if word in delete_words:
        await event.respond(f"❌ The word '{word}' is in the delete list and cannot be replaced.")
        return

    replacements = await get_user_data_key(user_id, "replacement_words", {})
    replacements[word] = replace_word
    await save_user_data(user_id, "replacement_words", replacements)
    await event.respond(f"✅ Replacement saved: '{word}' → '{replace_word}'")


async def handle_addsession(event, user_id):
    session_string = (event.text or "").strip()
    if not session_string:
        await event.respond("❌ Empty session string.")
        return
    try:
        encrypted = ecs(session_string)
        await save_user_data(user_id, "session_string", encrypted)
        try:
            await event.delete()
        except Exception:
            pass
        await event.respond("✅ Session string encrypted and saved successfully!")
    except Exception as e:
        await event.respond(f"❌ Error saving session string: {e}")


async def handle_deleteword(event, user_id):
    words_to_delete = (event.message.text or "").split()
    if not words_to_delete:
        await event.respond("❌ Please provide at least one word.")
        return
    delete_words = await get_user_data_key(user_id, "delete_words", [])
    delete_words = list(set(delete_words + words_to_delete))
    await save_user_data(user_id, "delete_words", delete_words)
    await event.respond(f"✅ Words added to delete list: {', '.join(words_to_delete)}")


async def handle_setthumb(event, user_id):
    if event.photo:
        temp_path = await event.download_media()
        try:
            thumb_path = f"{user_id}.jpg"
            if os.path.exists(thumb_path):
                os.remove(thumb_path)
            os.replace(temp_path, thumb_path)
            await event.respond("✅ Thumbnail saved successfully!")
        except Exception as e:
            await event.respond(f"❌ Error saving thumbnail: {e}")
    else:
        await event.respond("❌ Please send a photo. Operation cancelled.")


def generate_random_name(length=7):
    characters = string.ascii_letters + string.digits
    return "".join(random.choice(characters) for _ in range(length))


async def rename_file(file, sender, edit):
    try:
        delete_words = await get_user_data_key(sender, "delete_words", [])
        custom_rename_tag = (await get_user_data_key(sender, "rename_tag", "") or "").strip()
        replacements = await get_user_data_key(sender, "replacement_words", {})

        file_str = str(file)
        last_dot_index = file_str.rfind(".")
        if last_dot_index > 0:
            ext = file_str[last_dot_index + 1:]
            original_file_name = file_str[:last_dot_index]
            if ext.isalpha() and len(ext) <= 9:
                file_extension = "mp4" if ext.lower() in VIDEO_EXTENSIONS else ext
            else:
                file_extension = "mp4"
        else:
            original_file_name = file_str
            file_extension = "mp4"

        for word in delete_words:
            original_file_name = original_file_name.replace(word, "")

        for word, replace_word in replacements.items():
            original_file_name = original_file_name.replace(word, replace_word)

        base_name = original_file_name.strip() or generate_random_name()
        if custom_rename_tag:
            new_file_name = f"{base_name} {custom_rename_tag}.{file_extension}"
        else:
            new_file_name = f"{base_name}.{file_extension}"

        if new_file_name != file_str:
            os.rename(file, new_file_name)
        return new_file_name
    except Exception as e:
        print(f"Rename error: {e}")
        return file
