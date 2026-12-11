import os
import logging
import sqlite3
import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes,
)
from telegram.error import TelegramError

# ============================ CONFIG ============================
BOT_TOKEN = os.getenv("BOT_TOKEN", "PASTE_YOUR_BOT_TOKEN_HERE")

# Read admin IDs from env, split by comma, and convert to integers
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
        pass 

DB_PATH           = "bot.db"
AUTO_DELETE_SEC   = 5
FREE_DAYS         = 5
REMINDER_HOURS    = 4

# Converted to Raw GitHub Links so Telegram can send them directly
RESULTS_URLS = [
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Restored%20photograph%20with%20QR%20code%20and%20UI-2.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Conservatively%20restored%20photo%20of%20a%20data%20screen-5.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Faithfully%20restored%20photograph%20with%20preserved%20details-3.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Restored%20BTCUSDT%20trading%20screen-1.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Restored%20UI%20Photograph%20with%20Preserved%20Details-6.png",
    "https://raw.githubusercontent.com/nomarddesk/time4bet/main/Restored%20photo%20with%20preserved%20UI%20and%20QR-4.png"
]
# ================================================================

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# --------------------------- TEXTS -----------------------------
TEXTS = {
    "en": {
        "choose_lang": "Please choose your language / يرجى اختيار اللغة",
        "intro_messages": [
            "hi",
            "hello",
            "are you here with me? 👋",
            "We give you free signals every day for 5 days.",
            "From the profit you make, use it to buy our VIP package ($30).",
            "Ready? You can turn $5 into $879 in just 30 days! 🚀"
        ],
        "packages": ("📌 <b>Please note:</b> our FREE signals are only for <b>5 days</b>, "
                     "while our VIP is for <b>30 days</b>.\n\nSelect a package 👇"),
        "btn_vip": "💳 ($30) Sign me up for VIP",
        "btn_free": "📊 Let's use the free signal results for now",
        "free": ("✅ Here is your free signals channel:\n{FREE_CHANNEL_LINK}\n\n"
                 "⏳ Your free access lasts <b>5 days</b> only. Contact @{ADMIN} to upgrade "
                 "to VIP before it expires."),
        "vip": ("✅ Great choice!\n\nMessage our admin @{ADMIN} with this exact text:\n\n"
                "<i>“hello, i want to buy the vip so i can become debt free”</i>\n\n"
                "Your VIP will be activated right after payment."),
        "warn3": ("⚠️ <b>Warning:</b> 3 of your 5 free days are gone — only <b>2 days</b> left!\n\n"
                  "Contact @{ADMIN} now to upgrade to VIP and keep receiving signals."),
        "warn4": ("⚠️ <b>Final warning:</b> only <b>1 day</b> left of your free access!\n\n"
                  "Contact @{ADMIN} now to upgrade to VIP."),
        "expired": ("❌ Your 5-day free access has ended and you are being removed from the channel.\n\n"
                    "To keep receiving signals, contact @{ADMIN} to buy VIP."),
        "reminders": [
            "How I Turned My Life Around With One Click",
            "The Only Technical Analysis Channel You Will Ever Need...",
            "Trading is hard until you apply these 2 concepts",
            "If you have small Capital, then use this Strategy to raise ur Account",
            "The only 5 trading setups you'll ever need",
            "The moment i decided to focus ONLY on One Candle, EVERYTHING clicked",
        ],
        "result_line": "📈 A past result from our signals 👇",
        "reminder_footer": "💬 Contact @{ADMIN} to buy VIP before your 5-day free access expires.",
        "btn_join": "📢 Join free signals channel",
        "btn_admin": "💬 Message admin",
    },
    "ar": {
        "choose_lang": "يرجى اختيار اللغة / Please choose your language",
        "intro_messages": [
            "مرحباً",
            "أهلاً",
            "هل أنت معي؟ 👋",
            "نعطيك إشارات مجانية كل يوم لمدة 5 أيام.",
            "من الأرباح التي تحققها، استخدمها لشراء باقة VIP الخاصة بنا (30$).",
            "مستعد؟ يمكنك تحويل 5$ إلى 879$ في 30 يوم فقط! 🚀"
        ],
        "packages": ("📌 <b>ملاحظة:</b> إشاراتنا المجانية لمدة <b>5 أيام</b> فقط، "
                     "أما VIP فلمدة <b>30 يومًا</b>.\n\nاختر الباقة 👇"),
        "btn_vip": "💳 (30$) اشترك في VIP",
        "btn_free": "📊 سأستخدم نتائج الإشارات المجانية حاليًا",
        "free": ("✅ هذا رابط قناة الإشارات المجانية:\n{FREE_CHANNEL_LINK}\n\n"
                 "⏳ وصولك المجاني لمدة <b>5 أيام</b> فقط. راسل @{ADMIN} للترقية إلى VIP "
                 "قبل انتهاء المدة."),
        "vip": ("✅ اختيار ممتاز!\n\nراسل الأدمن @{ADMIN} بهذه الرسالة بالضبط:\n\n"
                "<i>«hello, i want to buy the vip so i can become debt free»</i>\n\n"
                "سيتم تفعيل VIP مباشرة بعد الدفع."),
        "warn3": ("⚠️ <b>تحذير:</b> مضى 3 أيام من أصل 5 أيام مجانية — بقي <b>يومان</b> فقط!\n\n"
                  "راسل @{ADMIN} الآن للترقية إلى VIP ومتابعة استلام الإشارات."),
        "warn4": ("⚠️ <b>تحذير أخير:</b> بقي <b>يوم واحد</b> فقط على انتهاء وصولك المجاني!\n\n"
                  "راسل @{ADMIN} الآن للترقية إلى VIP."),
        "expired": ("❌ انتهى وصولك المجاني (5 أيام) وسيتم إزالتك من القناة.\n\n"
                    "لمتابعة استلام الإشارات راسل @{ADMIN} للاشتراك في VIP."),
        "reminders": [
            "كيف غيّرت حياتي بنقرة واحدة",
            "قناة التحليل الفني الوحيدة التي ستحتاجها...",
            "التداول صعب حتى تطبق هذين المفهومين",
            "إذا كان رأس مالك صغيرًا، استخدم هذه الاستراتيجية لتنمية حسابك",
            "أفضل 5 نماذج تداول ستحتاجها فقط",
            "عندما قررت التركيز على شمعة واحدة فقط، انطلق كل شيء",
        ],
        "result_line": "📈 نتيجة من نتائجنا السابقة 👇",
        "reminder_footer": "💬 راسل @{ADMIN} لشراء VIP قبل انتهاء الـ5 أيام المجانية.",
        "btn_join": "📢 انضم لقناة الإشارات المجانية",
        "btn_admin": "💬 راسل الأدمن",
    },
}

# ---------------------------- DB -------------------------------
@contextmanager
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users(
            user_id        INTEGER PRIMARY KEY,
            lang           TEXT    DEFAULT 'en',
            joined_at      TEXT,
            status         TEXT    DEFAULT 'free',   -- free | vip | expired
            trial_started  INTEGER DEFAULT 0,
            warn_stage     INTEGER DEFAULT 0,
            reminder_index INTEGER DEFAULT 0,
            last_msg_id    INTEGER
        )""")

def get_user(user_id):
    with db() as con:
        row = con.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    return dict(row) if row else None

def ensure_user(user_id):
    u = get_user(user_id)
    if not u:
        with db() as con:
            con.execute("INSERT INTO users(user_id, joined_at) VALUES(?,?)",
                        (user_id, datetime.now(timezone.utc).isoformat()))
        u = get_user(user_id)
    return u

def set_user(user_id, **fields):
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    with db() as con:
        con.execute(f"UPDATE users SET {cols} WHERE user_id=?",
                    (*fields.values(), user_id))

def active_trial_users():
    with db() as con:
        rows = con.execute("SELECT * FROM users WHERE status='free' AND trial_started=1").fetchall()
    return [dict(r) for r in rows]

# ------------------ message replace / auto-delete --------------
async def _delete_later(bot, chat_id, message_id, delay=AUTO_DELETE_SEC):
    await asyncio.sleep(delay)
    try:
        await bot.delete_message(chat_id, message_id)
    except TelegramError:
        pass

async def send_new(bot, user_id, text, reply_markup=None, photo_url=None):
    """Send a message and delete the previous bot message 5s later."""
    u = get_user(user_id)
    old_id = u["last_msg_id"] if u else None
    try:
        if photo_url:
            msg = await bot.send_photo(user_id, photo_url,
                                       caption=text,
                                       parse_mode="HTML", reply_markup=reply_markup)
        else:
            msg = await bot.send_message(user_id, text,
                                         parse_mode="HTML", reply_markup=reply_markup)
    except TelegramError as e:
        log.warning("send to %s failed: %s", user_id, e)
        return None

    set_user(user_id, last_msg_id=msg.message_id)
    if old_id:
        asyncio.create_task(_delete_later(bot, user_id, old_id))
    return msg

def packages_kb(lang):
    t = TEXTS[lang]
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(t["btn_vip"],  callback_data="pkg:vip")],
        [InlineKeyboardButton(t["btn_free"], callback_data="pkg:free")],
    ])

# --------------------------- HANDLERS --------------------------
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = ensure_user(update.effective_user.id)
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("🇬🇧 English", callback_data="lang:en"),
        InlineKeyboardButton("🇸🇦 العربية", callback_data="lang:ar"),
    ]])
    await send_new(context.bot, u["user_id"], TEXTS[u["lang"]]["choose_lang"], reply_markup=kb)

async def cb_lang(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    lang = q.data.split(":")[1]
    uid = q.from_user.id
    ensure_user(uid)
    set_user(uid, lang=lang)
    t = TEXTS[lang]

    # Send the intro messages one by one with a 2-second delay
    for message in t["intro_messages"]:
        await send_new(context.bot, uid, message)
        await asyncio.sleep(2)
        
    # Finally, send the package selection message
    await send_new(context.bot, uid, t["packages"], reply_markup=packages_kb(lang))

async def cb_pkg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    action = q.data.split(":")[1]
    uid = q.from_user.id
    u = ensure_user(uid)
    t = TEXTS[u["lang"]]

    if action == "free":
        if not u["trial_started"]:
            set_user(uid, trial_started=1,
                     joined_at=datetime.now(timezone.utc).isoformat(),
                     status="free")
        text = t["free"].format(FREE_CHANNEL_LINK=FREE_CHANNEL_LINK, ADMIN=ADMIN_USERNAME)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(t["btn_join"], url=FREE_CHANNEL_LINK)]])
    else:
        text = t["vip"].format(ADMIN=ADMIN_USERNAME)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(t["btn_admin"],
                                                         url=f"https://t.me/{ADMIN_USERNAME}")]])

    await send_new(context.bot, uid, text, reply_markup=kb)

# --------------------------- REMINDERS -------------------------
async def _send_reminder(bot, u, idx):
    t = TEXTS[u["lang"]]
    title = t["reminders"][idx]
    text = (f"📢 <b>{title}</b>\n\n"
            f"{t['result_line']}\n\n"
            + t["reminder_footer"].format(ADMIN=ADMIN_USERNAME))
    
    photo_url = RESULTS_URLS[idx]
    
    await send_new(bot, u["user_id"], text, photo_url=photo_url)

async def job_reminders(context: ContextTypes.DEFAULT_TYPE):
    """Every 4 hours: rotate through the 6 messages."""
    for u in active_trial_users():
        joined = datetime.fromisoformat(u["joined_at"])
        if (datetime.now(timezone.utc) - joined).days >= FREE_DAYS:
            continue
        n = len(TEXTS["en"]["reminders"])
        idx = u["reminder_index"] % n
        await _send_reminder(context.bot, u, idx)
        set_user(u["user_id"], reminder_index=idx + 1)
        await asyncio.sleep(0.1)

# ----------------------- WARN / EXPIRE -------------------------
async def _kick_from_channel(bot, user_id):
    if not FREE_CHANNEL_ID:
        log.info(f"Skipping kick for {user_id} because FREE_CHANNEL_ID is not set.")
        return
        
    try:
        await bot.ban_chat_member(FREE_CHANNEL_ID, user_id)
        await bot.unban_chat_member(FREE_CHANNEL_ID, user_id)   # allow rejoin later
    except TelegramError as e:
        log.warning("kick %s failed: %s", user_id, e)

async def job_checks(context: ContextTypes.DEFAULT_TYPE):
    """Hourly: day-3 warning, day-4 final warning, day-5 removal."""
    now = datetime.now(timezone.utc)
    for u in active_trial_users():
        joined = datetime.fromisoformat(u["joined_at"])
        days = (now - joined).days
        t = TEXTS[u["lang"]]

        if days >= FREE_DAYS:
            await send_new(context.bot, u["user_id"],
                           t["expired"].format(ADMIN=ADMIN_USERNAME))
            await _kick_from_channel(context.bot, u["user_id"])
            set_user(u["user_id"], status="expired")
        elif days >= 4 and u["warn_stage"] < 4:
            await send_new(context.bot, u["user_id"],
                           t["warn4"].format(ADMIN=ADMIN_USERNAME))
            set_user(u["user_id"], warn_stage=4)
        elif days >= 3 and u["warn_stage"] < 3:
            await send_new(context.bot, u["user_id"],
                           t["warn3"].format(ADMIN=ADMIN_USERNAME))
            set_user(u["user_id"], warn_stage=3)
        await asyncio.sleep(0.05)

# ------------------------- ADMIN CMDS --------------------------
def _is_admin(update):
    return update.effective_user.id in ADMIN_IDS

def _target_id(update, context):
    if context.args:
        return int(context.args[0])
    if update.message.reply_to_message:
        return update.message.reply_to_message.from_user.id
    return None

async def cmd_vip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return
    uid = _target_id(update, context)
    if not uid:
        await update.message.reply_text("Usage: /vip <user_id>  (or reply to the user)")
        return
    ensure_user(uid)
    set_user(uid, status="vip")
    await update.message.reply_text(f"✅ {uid} is now VIP.")
    try:
        await context.bot.send_message(uid, "🎉 Your VIP access is now active. Welcome aboard!")
    except TelegramError:
        pass

async def cmd_unvip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return
    uid = _target_id(update, context)
    if not uid:
        await update.message.reply_text("Usage: /unvip <user_id>")
        return
    set_user(uid, status="expired")
    await update.message.reply_text(f"✅ {uid} removed from VIP.")

async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return
    with db() as con:
        total = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        trial = con.execute("SELECT COUNT(*) FROM users WHERE status='free' AND trial_started=1").fetchone()[0]
        vip   = con.execute("SELECT COUNT(*) FROM users WHERE status='vip'").fetchone()[0]
        exp   = con.execute("SELECT COUNT(*) FROM users WHERE status='expired'").fetchone()[0]
    await update.message.reply_text(
        f"👥 Total: {total}\n🆓 In trial: {trial}\n💎 VIP: {vip}\n❌ Expired: {exp}")

async def cmd_testremind(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return
    u = ensure_user(update.effective_user.id)
    for i in range(len(TEXTS["en"]["reminders"])):
        await _send_reminder(context.bot, u, i)
        await asyncio.sleep(2)
    await update.message.reply_text("✅ Test reminders sent.")

async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Your ID: {update.effective_user.id}")

# ---------------------------- MAIN -----------------------------
def main():
    init_db()
    
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    if app.job_queue is None:
        raise RuntimeError("Install with: pip install 'python-telegram-bot[job-queue]'")

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("vip", cmd_vip))
    app.add_handler(CommandHandler("unvip", cmd_unvip))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("testremind", cmd_testremind))

    app.add_handler(CallbackQueryHandler(cb_lang, pattern=r"^lang:"))
    app.add_handler(CallbackQueryHandler(cb_pkg,  pattern=r"^pkg:"))

    # every 4 hours -> reminder rotation
    app.job_queue.run_repeating(job_reminders, interval=REMINDER_HOURS * 3600, first=60)
    # every hour -> day-3 warning / day-4 final / day-5 removal
    app.job_queue.run_repeating(job_checks, interval=3600, first=120)

    log.info("Bot started.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
