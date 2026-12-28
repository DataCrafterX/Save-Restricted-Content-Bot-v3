# Save Restricted Content Bot (Personal / Free Edition)

A clean, free, personal-use Telegram bot based on `Save-Restricted-Content-Bot-v3` (Pyrogram + Telethon + local SQLite + yt-dlp). No MongoDB account, no premium paywalls, no force-sub checks, and no obfuscated handlers.

## Features

- Save single posts (`/single`) or batches (`/batch`) from public and private Telegram channels/groups (even where forwarding is restricted).
- Works out of the box with a single `BOT_TOKEN` (optional `/setbot` if you want a separate upload bot).
- Zero external database required — uses a tiny local SQLite file (`bot_data.db`, only ~KB) storing settings and encrypted session strings. Downloaded media is automatically deleted after uploading to Telegram.
- Encrypted Telegram session login (`/login` / `/logout`) for private channel/group access.
- Download videos (`/dl`) and MP3 audio (`/adl`) from YouTube, Instagram, and other yt-dlp supported sites.
- Customizable `/settings`: target chat/topic ID, custom caption, rename tag, word replace/remove, custom thumbnail, and encrypted session string login.
- Optional >2GB file upload support when `STRING` (Telegram Premium session string) and `LOG_GROUP` are configured.

## Commands

| Command | Description |
| --- | --- |
| `/start` | Start the bot and view quick instructions |
| `/single` | Save a single Telegram post |
| `/batch` | Save multiple posts in bulk from a starting link |
| `/login` | Log in with your Telegram account (for private channels/groups) |
| `/logout` | Log out and delete your saved session |
| `/dl <link>` | Download video via yt-dlp |
| `/adl <link>` | Download audio (MP3) via yt-dlp |
| `/settings` | Configure upload target chat, caption, rename tag, word filters, thumbnail, or session |
| `/status` | Check login status, custom bot status, and upload target |
| `/setbot <token>` | Optional: use a separate bot token for uploads |
| `/rembot` | Remove custom bot token and switch back to the main bot |
| `/cancel` / `/stop` | Cancel active login, settings prompt, or batch job |
| `/set` | Configure Telegram command menu |
| `/help` | Show command overview |

## Quick Setup (Android / Termux)

Install **Termux from F-Droid** (the Play Store build is outdated and breaks `pkg update`), then run:

```bash
pkg install -y git
git clone https://github.com/DataCrafterX/Save-Restricted-Content-Bot-v3.git
cd Save-Restricted-Content-Bot-v3
chmod +x setup_termux.sh run.sh
./setup_termux.sh
nano .env      # API_ID, API_HASH, BOT_TOKEN fill karo
./run.sh
```

`run.sh` automatically enables `termux-wake-lock` so Android keeps the bot alive when the screen turns off.

## Quick Setup (Linux / VPS)

```bash
chmod +x setup.sh run.sh
./setup.sh
nano .env      # API_ID, API_HASH, BOT_TOKEN fill karo
./run.sh
```

Required variables in `.env`:
- `API_ID` — Integer from [my.telegram.org](https://my.telegram.org/auth)
- `API_HASH` — String from [my.telegram.org](https://my.telegram.org/auth)
- `BOT_TOKEN` — Token from [@BotFather](https://t.me/BotFather)

Optional variables:
- `BOT_NAME`, `DATA_DB_PATH`, `OWNER_ID`, `MAX_BATCH_LIMIT`, `MASTER_KEY`, `IV_KEY`
- `STRING` and `LOG_GROUP` (only for >2GB uploads)
- `YT_COOKIES` and `INSTA_COOKIES` (Netscape format cookies for yt-dlp)

To keep it running in the background on a VPS:

```bash
tmux new -s tgbot './run.sh'
# Detach: Ctrl+B, then D
# Reattach: tmux attach -t tgbot
```

> **Security:** Never commit `.env`, `*.session`, or `*.db` files to GitHub. All are already listed in `.gitignore`.
