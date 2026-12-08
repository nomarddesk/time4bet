"""Telegram bot with a global mode, switchable only by an admin."""
import json
import logging
import os
import sqlite3
import time
import urllib.request
import urllib.error
from decimal import Decimal, InvalidOperation

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("bot")

INTERVAL = 4 * 60 * 60
MAX_REMINDERS = 4
MODE_CRYPTO = "crypto"
MODE_WELCOME = "welcome"

GLOSSARY = {
    "بيتكوين (BTC)": "عملة رقمية لامركزية تُنقل عبر شبكة بيتكوين.",
    "إيثريوم (ETH)": "شبكة بلوكتشين تدعم العقود الذكية والتطبيقات اللامركزية.",
    "البلوكتشين": "سجل موزّع تُسجّل فيه المعاملات ضمن كتل مترابطة.",
    "المحفظة": "أداة لإدارة المفاتيح التي تتيح الوصول إلى الأصول الرقمية.",
    "المفتاح الخاص": "معلومة سرية تُستخدم لتوقيع المعاملات. لا تشاركها مع أحد.",
    "العملة المستقرة": "أصل رقمي يسعى إلى تتبع قيمة أصل مرجعي، وقد يفقد ارتباطه به.",
    "رسوم الشبكة": "تكلفة معالجة معاملة على شبكة بلوكتشين.",
    "العقد الذكي": "برنامج يُنفّذ وفق قواعد محددة على شبكة بلوكتشين.",
}
QUESTIONS = [
    ("هل ينبغي مشاركة العبارة السرية لمحفظتك؟", ["نعم", "لا"], 1,
     "العبارة السرية تمنح حاملها إمكانية التحكم في المحفظة."),
    ("كيف تتحقق من عنوان التحويل؟", ["أراجعه قبل الإرسال", "أرسل دون مراجعة"], 0,
     "راجع العنوان والشبكة قبل تأكيد أي تحويل."),
    ("ما التصرف الأفضل تجاه رابط مجهول يطلب مفتاحك الخاص؟", ["أفتحه وأشارك المفتاح", "أتجنبه ولا أشارك المفتاح"], 1,
     "لا تدخل مفتاحك الخاص في موقع أو تطبيق غير موثوق."),
]
MENU = ["📚 قاموس العملات الرقمية", "🧮 حاسبة العملات الرقمية", "🛡 اختبار أمان العملات الرقمية"]


def markup(rows):
    return {"inline_keyboard": rows}


def btn(label, data):
    return {"text": label, "callback_data": data}


def format_conversion(text):
    parts = text.replace(",", "").split()
    if len(parts) != 2:
        raise ValueError
    amount, rate = map(Decimal, parts)
    if not amount.is_finite() or not rate.is_finite() or amount < 0 or rate < 0:
        raise ValueError
    return format(amount * rate, "f")


class TelegramError(RuntimeError):
    def __init__(self, code, description, parameters=None):
        super().__init__(description)
        self.code = code
        self.parameters = parameters or {}


class Bot:
    def __init__(self, token, default_mode, admin_id, database, video="", signup_url="", name=""):
        self.token = token
        self.default_mode = default_mode
        self.admin_id = admin_id
        self.video = video
        self.signup_url = signup_url
        self.name = name
        self.db = sqlite3.connect(database)
        self.db.execute("CREATE TABLE IF NOT EXISTS subscribers(chat INTEGER PRIMARY KEY, due INTEGER NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS reminder_history(chat INTEGER PRIMARY KEY, sent INTEGER NOT NULL DEFAULT 0)")
        self.db.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self.db.commit()
        self.pending_calc = set()
        self.quiz = {}

    # ---------- persistent global mode ----------

    def get_mode(self):
        row = self.db.execute("SELECT value FROM settings WHERE key='mode'").fetchone()
        return row[0] if row else self.default_mode

    def set_mode(self, mode):
        with self.db:
            self.db.execute(
                "INSERT INTO settings(key,value) VALUES('mode',?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (mode,),
            )

    def is_admin(self, user_id):
        return self.admin_id is not None and user_id == self.admin_id

    # ---------- Telegram API ----------

    def api(self, method, **data):
        req = urllib.request.Request(
            "https://api.telegram.org/bot" + self.token + "/" + method,
            data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                result = json.load(response)
        except urllib.error.HTTPError as exc:
            try:
                result = json.load(exc)
            except Exception:
                raise TelegramError(exc.code, "Telegram HTTP error") from None
        except urllib.error.URLError as exc:
            raise TelegramError(0, f"Network error: {exc.reason}") from None
        if not result.get("ok"):
            raise TelegramError(result.get("error_code", 0), result.get("description", ""), result.get("parameters"))
        return result["result"]

    def send(self, chat, text, keyboard=None):
        data = {"chat_id": chat, "text": text}
        if keyboard:
            data["reply_markup"] = keyboard
        return self.api("sendMessage", **data)

    # ---------- screens ----------

    def crypto_menu(self, chat):
        self.pending_calc.discard(chat)
        self.quiz.pop(chat, None)
        self.send(chat, "مرحبًا بك في عالم العملات الرقمية!\n\n"
                  "تعرّف على مفاهيم العملات الرقمية، واحسب قيم الأصول الرقمية، "
                  "واختبر معرفتك بأمان البلوكتشين.\n\nاختر إحدى الأدوات للبدء.",
                  {"keyboard": [[{"text": x}] for x in MENU], "resize_keyboard": True})

    def signup_button(self):
        return {"text": "سجّل الآن", "url": self.signup_url}

    def welcome(self, chat):
        self.pending_calc.discard(chat)
        self.quiz.pop(chat, None)
        
        # Automatically subscribe the user if they haven't reached the 4-reminder limit
        if self.reminders_sent(chat) < MAX_REMINDERS:
            self.set_subscription(chat, True)

        text = f"مرحبًا بك في {self.name}!"
        if self.reminders_sent(chat) < MAX_REMINDERS:
            text += "\n\n🔔 التذكيرات نشطة الآن وستُرسل كل 4 ساعات (بحد أقصى 4 رسائل). أرسل /stop لإيقافها."

        # Only the signup button is sent now
        keyboard = markup([[self.signup_button()]])
        
        # An inline keyboard cannot remove an existing reply keyboard.
        # Send the welcome text with ReplyKeyboardRemove before the video.
        self.send(chat, text, {"remove_keyboard": True})
        try:
            self.api("sendVideo", chat_id=chat, video=self.video,
                     supports_streaming=True, reply_markup=keyboard)
        except TelegramError as exc:
            LOG.warning("Video send failed (code %s); using text.", exc.code)
            self.send(chat, "التسجيل في " + self.name, keyboard)

    def question(self, chat, index, score):
        if index >= len(QUESTIONS):
            self.quiz.pop(chat, None)
            self.send(chat, f"النتيجة: {score} من {len(QUESTIONS)}")
            return
        self.quiz[chat] = (index, score)
        q, choices, _, _ = QUESTIONS[index]
        self.send(chat, q, markup([[btn(choice, f"q:{index}:{i}")] for i, choice in enumerate(choices)]))

    # ---------- subscriptions ----------

    def reminders_sent(self, chat):
        row = self.db.execute("SELECT sent FROM reminder_history WHERE chat=?", (chat,)).fetchone()
        return row[0] if row else 0

    def set_subscription(self, chat, enabled):
        if enabled:
            if self.reminders_sent(chat) >= MAX_REMINDERS:
                return False
            self.db.execute("INSERT OR IGNORE INTO subscribers(chat,due) VALUES (?,?)",
                            (chat, int(time.time()) + INTERVAL))
        else:
            self.db.execute("DELETE FROM subscribers WHERE chat=?", (chat,))
        self.db.commit()
        return True

    # ---------- update routing ----------

    def handle(self, update):
        cb = update.get("callback_query")
        msg = update.get("message") or (cb or {}).get("message")
        if not msg or msg.get("chat", {}).get("type") != "private":
            return
        chat = msg["chat"]["id"]
        user = (cb or {}).get("from") or msg.get("from") or {}
        user_id = user.get("id")
        mode = self.get_mode()

        if cb:
            self.api("answerCallbackQuery", callback_query_id=cb["id"])
            action = cb.get("data", "")
            
            if mode != MODE_CRYPTO:
                return
            if action.startswith("g:"):
                try:
                    i = int(action.split(":", 1)[1])
                except ValueError:
                    return
                words = list(GLOSSARY)
                if 0 <= i < len(words):
                    self.send(chat, words[i] + "\n\n" + GLOSSARY[words[i]])
            elif action.startswith("q:"):
                try:
                    _, i, answer = action.split(":")
                    i, answer = int(i), int(answer)
                except ValueError:
                    return
                state = self.quiz.get(chat)
                if state and state[0] == i and 0 <= i < len(QUESTIONS) and 0 <= answer < len(QUESTIONS[i][1]):
                    _, _, correct, explanation = QUESTIONS[i]
                    self.quiz.pop(chat, None)
                    self.send(chat, ("إجابة صحيحة! " if answer == correct else "إجابة غير صحيحة. ") + explanation)
                    self.question(chat, i + 1, state[1] + int(answer == correct))
            return

        text = msg.get("text", "").strip()
        command = text.split(maxsplit=1)[0].split("@")[0] if text else ""

        # Admin-only global mode control
        if command in ("/reverse", "/redirect", "/mode"):
            if not self.is_admin(user_id):
                LOG.warning("Unauthorized attempt: %s from %s", command, user_id)
                return
            if command == "/reverse":
                self.set_mode(MODE_CRYPTO)
                self.send(chat, "✅ تم تحويل البوت إلى وضع تعليم العملات الرقمية.\n"
                                "المستخدمون الذين يرسلون /start سيرون أدوات العملات الرقمية.")
            elif command == "/redirect":
                self.set_mode(MODE_WELCOME)
                self.send(chat, "✅ تم تحويل البوت إلى وضع Time4Bets.\n"
                                "المستخدمون الذين يرسلون /start سيرون فيديو التسجيل وزر التسجيل.")
            else:
                label = "تعليم العملات الرقمية" if mode == MODE_CRYPTO else "Time4Bets"
                self.send(chat, f"الوضع الحالي: {label}")
            return

        # Anyone can stop reminders
        if command == "/stop":
            self.set_subscription(chat, False)
            self.send(chat, "تم إيقاف التذكيرات.")
            return

        if command in ("/start", "/menu"):
            if mode == MODE_CRYPTO:
                self.crypto_menu(chat)
            elif command == "/start":
                self.welcome(chat)
            return

        if mode == MODE_CRYPTO:
            self.handle_crypto_text(chat, text)

    def handle_crypto_text(self, chat, text):
        if text == MENU[0]:
            self.pending_calc.discard(chat)
            self.quiz.pop(chat, None)
            self.send(chat, "اختر المصطلح:",
                      markup([[btn(word, f"g:{i}")] for i, word in enumerate(GLOSSARY)]))
        elif text == MENU[1]:
            self.quiz.pop(chat, None)
            self.pending_calc.add(chat)
            self.send(chat, "أرسل الكمية ثم سعر الوحدة بعملة تريدها، مفصولين بمسافة.\n"
                            "مثال: 0.5 2000\nالناتج: 1000.\n"
                            "السعر يُدخل يدويًا وليس سعرًا مباشرًا.")
        elif text == MENU[2]:
            self.pending_calc.discard(chat)
            self.question(chat, 0, 0)
        elif chat in self.pending_calc:
            try:
                self.send(chat, "القيمة الإجمالية: " + format_conversion(text))
                self.pending_calc.discard(chat)
            except (ValueError, InvalidOperation):
                self.send(chat, "أدخل رقمين صالحين، مثل: 0.5 2000")
        else:
            self.crypto_menu(chat)

    # ---------- background reminders ----------

    def reminders(self):
        now = int(time.time())
        due = self.db.execute("SELECT chat FROM subscribers WHERE due <= ? ORDER BY due LIMIT 30", (now,)).fetchall()
        for (chat,) in due:
            if self.reminders_sent(chat) >= MAX_REMINDERS:
                self.set_subscription(chat, False)
                continue
            try:
                # Only the signup button is sent, no unsubscribe inline button
                self.send(chat, "التسجيل في " + self.name, markup([[self.signup_button()]]))
                
                # Increment only after Telegram accepts the reminder.
                with self.db:
                    self.db.execute(
                        "INSERT INTO reminder_history(chat,sent) VALUES (?,1) "
                        "ON CONFLICT(chat) DO UPDATE SET sent=sent+1", (chat,))
                    if self.reminders_sent(chat) >= MAX_REMINDERS:
                        self.db.execute("DELETE FROM subscribers WHERE chat=?", (chat,))
                    else:
                        self.db.execute("UPDATE subscribers SET due=? WHERE chat=?",
                                        (int(time.time()) + INTERVAL, chat))
                continue
            except TelegramError as exc:
                if exc.code in (400, 403):
                    self.set_subscription(chat, False)
                    continue
                next_due = int(time.time()) + max(60, exc.parameters.get("retry_after", 0))
            except (OSError, TimeoutError):
                next_due = int(time.time()) + 60
            self.db.execute("UPDATE subscribers SET due=? WHERE chat=?", (next_due, chat))
            self.db.commit()

    # ---------- main loop ----------

    def run(self):
        offset = None
        
        # Handle Unauthorized errors gracefully at startup
        while True:
            try:
                self.api("deleteWebhook", drop_pending_updates=False)
                break
            except TelegramError as exc:
                if exc.code == 401:
                    LOG.error("❌ Telegram API returned 401 Unauthorized.")
                    LOG.error("The BOT_TOKEN is invalid, expired, or has extra spaces. Please check your environment variables.")
                    raise SystemExit(1)
                LOG.warning("Failed to delete webhook (Error %s). Retrying in 5s...", exc.code)
                time.sleep(5)
            except (OSError, TimeoutError):
                LOG.warning("Network error at startup. Retrying in 5s...")
                time.sleep(5)

        # Main polling loop
        while True:
            try:
                params = {"timeout": 20, "allowed_updates": ["message", "callback_query"]}
                if offset is not None:
                    params["offset"] = offset
                for update in self.api("getUpdates", **params):
                    try:
                        self.handle(update)
                    except Exception as exc:
                        LOG.warning("Update failed: %s", type(exc).__name__)
                    offset = update["update_id"] + 1
                self.reminders()
            except TelegramError as exc:
                LOG.warning("Telegram error %s", exc.code)
                time.sleep(max(5, exc.parameters.get("retry_after", 0)))
            except (OSError, TimeoutError, ValueError):
                LOG.warning("Connection interrupted; retrying.")
                time.sleep(5)


def main():
    token = os.environ.get("BOT_TOKEN", "").strip()
    seed_raw = os.environ.get("BOT_KIND", "").strip().lower()
    admin_raw = os.environ.get("ADMIN_ID", "").strip()
    admin_id = int(admin_raw) if admin_raw.isdigit() else None
    video = os.environ.get("VIDEO_URL", "").strip()
    signup = os.environ.get("SIGNUP_URL", "").strip()
    name = os.environ.get("WELCOME_NAME", "").strip()

    seed_mode = MODE_CRYPTO
    if seed_raw in ("", MODE_CRYPTO):
        pass
    elif seed_raw == "combined":
        LOG.warning("BOT_KIND=combined is no longer supported; seeding mode as 'crypto'. "
                    "Use /reverse and /redirect to switch at runtime.")
    elif seed_raw == MODE_WELCOME:
        seed_mode = MODE_WELCOME
    else:
        raise SystemExit(f"BOT_KIND={seed_raw!r} is not valid. Set it to 'crypto' or 'welcome', "
                         f"or leave it unset (defaults to 'crypto').")

    if not token:
        raise SystemExit("BOT_TOKEN is missing or empty.")

    welcome_configured = bool(video and signup.startswith("https://") and name)
    if seed_mode == MODE_WELCOME and not welcome_configured:
        raise SystemExit("Welcome mode requires VIDEO_URL, SIGNUP_URL (HTTPS), and WELCOME_NAME.")
    if not welcome_configured:
        LOG.warning("VIDEO_URL / SIGNUP_URL / WELCOME_NAME not fully configured; "
                    "/redirect will fail at runtime until they are set.")
    if admin_id is None:
        LOG.warning("ADMIN_ID not set; /reverse and /redirect will be ignored.")

    LOG.info("Starting: seed_mode=%s admin_id=%s welcome_configured=%s",
             seed_mode, admin_id, welcome_configured)

    db = os.environ.get("DATABASE_PATH", "bot.sqlite3")
    os.makedirs(os.path.dirname(os.path.abspath(db)), exist_ok=True)
    Bot(token, seed_mode, admin_id, db, video, signup, name).run()


if __name__ == "__main__":
    main()
