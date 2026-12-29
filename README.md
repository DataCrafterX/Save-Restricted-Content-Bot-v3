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
| `/single` | Save a single post (or `/single <link>` in one line; works in DM, groups & channels) |
| `/batch` | Save posts in bulk (or `/batch <link> <count>` in one line; works in DM, groups & channels) |
| `/login` | Log in with your Telegram account via DM (for private channels/groups) |
| `/logout` | Log out and delete your saved session (DM only) |
| `/dl <link>` | Download video via yt-dlp (honors `/settings` target chat when sent in DM) |
| `/adl <link>` | Download audio (MP3) via yt-dlp (honors `/settings` target chat when sent in DM) |
| `/id` | Get the current chat/channel ID (and topic ID if in a forum group) |
| `/settings` | Configure upload target chat, caption, rename tag, word filters, thumbnail, or session (DM only) |
| `/status` | Check login status, custom bot status, and upload target (DM only) |
| `/setbot <token>` | Optional: use a separate bot token for uploads (DM only) |
| `/rembot` | Remove custom bot token and switch back to the main bot (DM only) |
| `/cancel` / `/stop` | Cancel active login, settings prompt, or batch job |
| `/set` | Configure Telegram command menu |
| `/help` | Show command overview |

## Using in a Channel

1. Add your bot as **Admin** in your channel (with **Post Messages** permission).
2. *(Optional, for private source channels)* Send `/login` once in the bot's private DM.
3. **Option A — Run directly inside the channel:**
   - Post `/single https://t.me/channel/123` or `/batch https://t.me/channel/123 10` inside the channel.
   - Saved posts appear right inside that channel (status messages auto-delete on success).
4. **Option B — Control from DM, upload to channel:**
   - Send `/id` inside the channel to copy its `-100xxxxxxxxxx` ID.
   - In the bot's private DM, run `/settings` → **Set Chat ID** → paste the channel ID (or `-100xxxxxxxxxx/TOPIC_ID` for forum topics).
   - Now `/single`, `/batch`, `/dl`, and `/adl` from DM upload straight to your channel!

## Free Cloud Deploy (Fastest — 0% Phone Internet!)

Run the bot on datacenter internet instead of slow mobile data:

- **Render (Free, no card):** Sign in at [render.com](https://render.com) → **New** → **Blueprint** → connect this GitHub repo (uses `render.yaml` + `Dockerfile`). Add `API_ID`, `API_HASH`, `BOT_TOKEN` (and optional `OWNER_ID`, `STRING`). Ping `/health` every 10 minutes using free [UptimeRobot](https://uptimerobot.com) or [cron-job.org](https://cron-job.org) so it stays awake.
- **Hugging Face Spaces (Free Docker):** Create a **Docker** Space on [huggingface.co/spaces](https://huggingface.co/spaces), push this repo, and add `API_ID`, `API_HASH`, `BOT_TOKEN` under **Settings → Variables and secrets** (uses port `7860` automatically).
- **Oracle Cloud Always Free (Best 24×7 persistent VM):** Create an Ubuntu VM, clone this repo, and run `./setup.sh && ./run.sh` (keeps `bot_data.db` permanently on disk).

> **Note:** Free ephemeral Docker hosts (Render / HF Spaces) reset local `bot_data.db` on rebuild/redeploy. Set your `STRING` (Pyrogram session string) as a secret env var if you want private-channel login to persist across redeploys.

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
