# Arabic Telegram bots

Two independent bot deployments, not a hidden destination switch. Python 3.10+; no dependencies.

## Crypto education bot
Create a token in @BotFather, set BOT_KIND=crypto, then run `python bot.py`.
The Arabic menu includes glossary, manual conversion calculator and a security quiz.

## Branded welcome bot
Use a different token and bot clearly named for its actual destination. Set BOT_KIND=welcome, WELCOME_NAME, SIGNUP_URL and VIDEO_URL. VIDEO_URL can be a public direct MP4 URL (including a GitHub raw file URL) or Telegram video file ID. Use video files within Telegram's supported limits. The signup URL must be HTTPS. The bot sends the video and Arabic welcome caption, and offers four-hour reminders. Only users who opt in receive the link; /stop or the unsubscribe button removes them. Use the welcome bot only for lawful, permitted audiences, and not as a replacement for an unrelated advertised destination.

Set DATABASE_PATH to a persistent disk location for the welcome bot (e.g. /var/data/welcome.sqlite3). Run a single instance per bot token. No secrets should be committed to GitHub.

Start command: `python bot.py`. The project works as a long-running Python worker.
