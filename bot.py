# ============================ CONFIG ============================
BOT_TOKEN = os.getenv("BOT_TOKEN", "PASTE_YOUR_BOT_TOKEN_HERE")

admin_ids_str = os.getenv("ADMIN_IDS", "123456789")
ADMIN_IDS = {int(x.strip()) for x in admin_ids_str.split(",") if x.strip().isdigit()}

ADMIN_USERNAME    = os.getenv("ADMIN_USERNAME", "Ala_Trading_Support")
FREE_CHANNEL_LINK = os.getenv("FREE_CHANNEL_LINK", "https://t.me/+PQ4JcxcKXBIwMGE0")

# If FREE_CHANNEL_ID is not provided in Railway, it will default to None
FREE_CHANNEL_ID   = os.getenv("FREE_CHANNEL_ID", None)
if FREE_CHANNEL_ID:
    try:
        FREE_CHANNEL_ID = int(FREE_CHANNEL_ID)
    except ValueError:
        pass # In case they ever pass a username instead of an ID

DB_PATH           = "bot.db"
AUTO_DELETE_SEC   = 5
FREE_DAYS         = 5
REMINDER_HOURS    = 4

RESULTS_URLS = [
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Restored%20photograph%20with%20QR%20code%20and%20UI-2.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Conservatively%20restored%20photo%20of%20a%20data%20screen-5.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Faithfully%20restored%20photograph%20with%20preserved%20details-3.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Restored%20BTCUSDT%20trading%20screen-1.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Restored%20UI%20Photograph%20with%20Preserved%20Details-6.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Restored%20photo%20with%20preserved%20UI%20and%20QR-4.png"
]
# ================================================================
