"""Telegram bot with a public menu and user-selected sections."""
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
CRYPTO_SECTION = "📚 تعليم العملات الرقمية"
WELCOME_SECTION = "🎬 Time4Bets — المراهنات"
SERVICES_LABEL = "🔙 الخدمات"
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
    def __init__(self, token, role, database, video="", signup_url="", name=""):
        self.token = token
        self.role = role
        self.video = video
        self.signup_url = signup_url
        self.name = name
        self.db = sqlite3.connect(database)
        self.db.execute("CREATE TABLE IF NOT EXISTS subscribers(chat INTEGER PRIMARY KEY, due INTEGER NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS reminder_history(chat INTEGER PRIMARY KEY, sent INTEGER NOT NULL DEFAULT 0)")
        self.db.commit()
        self.pending_calc = set()
        self.quiz = {}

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
        if not result.get("ok"):
            raise TelegramError(result.get("error_code", 0), result.get("description", ""), result.get("parameters"))
        return result["result"]

    def send(self, chat, text, keyboard=None):
        data = {"chat_id": chat, "text": text}
        if keyboard:
            data["reply_markup"] = keyboard
        return self.api("sendMessage", **data)

    def public_menu(self, chat):
        self.pending_calc.discard(chat)
        self.quiz.pop(chat, None)
        rows = []
        if self.role in ("crypto", "combined"):
            rows.append([{"text": CRYPTO_SECTION}])
        if self.role in ("welcome", "combined"):
            rows.append([{"text": WELCOME_SECTION}])
        self.send(chat, "مرحبًا! اختر الخدمة التي تريد استخدامها.",
                  {"keyboard": rows, "resize_keyboard": True})

    def crypto_menu(self, chat):
        self.pending_calc.discard(chat)
        self.quiz.pop(chat, None)
        rows = [[{"text": x}] for x in MENU]
        if self.role == "combined":
            rows.append([{"text": SERVICES_LABEL}])
        self.send(chat, "مرحبًا بك في عالم العملات الرقمية!\n\n"
                  "تعرّف على مفاهيم العملات الرقمية، واحسب قيم الأصول الرقمية، "
                  "واختبر معرفتك بأمان البلوكتشين.\n\nاختر إحدى الأدوات للبدء.",
                  {"keyboard": rows, "resize_keyboard": True})

    def signup_button(self):
        return {"text": "سجّل الآن", "url": self.signup_url}

    def welcome(self, chat):
        self.pending_calc.discard(chat)
        self.quiz.pop(chat, None)
        text = f"مرحبًا بك في {self.name}!"
        rows = [[self.signup_button()]]
        if self.reminders_sent(chat) < MAX_REMINDERS:
            if self.db.execute("SELECT 1 FROM subscribers WHERE chat=?", (chat,)).fetchone():
                rows.append([btn("إيقاف التذكيرات", "unsubscribe")])
            else:
                remaining = MAX_REMINDERS - self.reminders_sent(chat)
                rows.append([btn(f"تفعيل التذكيرات (كل 4 ساعات، حتى {remaining})", "subscribe")])
        if self.role == "combined":
            rows.append([btn(SERVICES_LABEL, "services")])
        keyboard = markup(rows)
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

    def handle(self, update):
        cb = update.get("callback_query")
        msg = update.get("message") or (cb or {}).get("message")
        if not msg or msg.get("chat", {}).get("type") != "private":
            return
        chat = msg["chat"]["id"]
        if cb:
            self.api("answerCallbackQuery", callback_query_id=cb["id"])
            action = cb.get("data", "")
            if action == "services" and self.role == "combined":
                self.public_menu(chat)
                return
            if self.role in ("welcome", "combined") and action in ("subscribe", "unsubscribe"):
                enabled = action == "subscribe"
                success = self.set_subscription(chat, enabled)
                if not success:
                    self.send(chat, "لقد تلقيت جميع التذكيرات الأربع بالفعل.")
                elif enabled:
                    self.send(chat, "تم تفعيل التذكيرات كل أربع ساعات. أربع رسائل كحد أقصى. /stop لإيقافها.")
                else:
                    self.send(chat, "تم إيقاف التذكيرات.")
                return
            if self.role == "welcome":
                return
            if action.startswith("g:"):
                i = int(action.split(":")[1])
                words = list(GLOSSARY)
                if 0 <= i < len(words):
                    self.send(chat, words[i] + "\n\n" + GLOSSARY[words[i]])
            elif action.startswith("q:"):
                _, i, answer = action.split(":")
                i, answer = int(i), int(answer)
                state = self.quiz.get(chat)
                if state and state[0] == i and 0 <= answer < len(QUESTIONS[i][1]):
                    _, _, correct, explanation = QUESTIONS[i]
                    self.quiz.pop(chat, None)
                    self.send(chat, ("إجابة صحيحة! " if answer == correct else "إجابة غير صحيحة. ") + explanation)
                    self.question(chat, i + 1, state[1] + int(answer == correct))
            return

        text = msg.get("text", "").strip()
        command = text.split(maxsplit=1)[0].split("@")[0] if text else ""

        # --- /stop always allowed for reminder-enabled roles ---
        if self.role in ("welcome", "combined") and command == "/stop":
            self.set_subscription(chat, False)
            self.send(chat, "تم إيقاف التذكيرات.")
            return

        # --- /start and "back to services" always show the picker ---
        if command == "/start" or (self.role == "combined" and text == SERVICES_LABEL):
            self.public_menu(chat)
            return

        # --- route to a section ---
        if self.role in ("crypto", "combined") and (command == "/reverse" or text == CRYPTO_SECTION):
            self.set_subscription(chat, False)
            self.crypto_menu(chat)
            return
        if self.role in ("welcome", "combined") and (command == "/redirect" or text == WELCOME_SECTION):
            self.welcome(chat)
            return

        # --- welcome-only role: anything else returns to the picker ---
        if self.role == "welcome":
            self.public_menu(chat)
            return

        # --- crypto tools (crypto or combined) ---
        if command == "/menu":
            self.crypto_menu(chat)
        elif text == MENU[0]:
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
            if self.role == "combined":
                self.public_menu(chat)
            else:
                self.crypto_menu(chat)

    def reminders(self):
        if self.role not in ("welcome", "combined"):
            return
        now = int(time.time())
        due = self.db.execute("SELECT chat FROM subscribers WHERE due <= ? ORDER BY due LIMIT 30", (now,)).fetchall()
        for (chat,) in due:
            if self.reminders_sent(chat) >= MAX_REMINDERS:
                self.set_subscription(chat, False)
                continue
            try:
                self.send(chat, "التسجيل في " + self.name,
                          markup([[self.signup_button()],
                                  [btn("إيقاف التذكيرات", "unsubscribe")]]))
                # Increment only after Telegram accepts the reminder.
                with self.db:
                    self.db.execute("INSERT INTO reminder_history(chat,sent) VALUES (?,1) ON CONFLICT(chat) DO UPDATE SET sent=sent+1", (chat,))
                    if self.reminders_sent(chat) >= MAX_REMINDERS:
                        self.db.execute("DELETE FROM subscribers WHERE chat=?", (chat,))
                    else:
                        self.db.execute("UPDATE subscribers SET due=? WHERE chat=?", (int(time.time())+INTERVAL,chat))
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

    def run(self):
        offset = None
        self.api("deleteWebhook", drop_pending_updates=False)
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
    role = os.environ.get("BOT_KIND", "crypto")
    token = os.environ.get("BOT_TOKEN", "")
    video = os.environ.get("VIDEO_URL", "")
    signup = os.environ.get("SIGNUP_URL", "")
    name = os.environ.get("WELCOME_NAME", "")
    if role not in ("crypto", "welcome", "combined") or not token:
        raise SystemExit("Configure BOT_TOKEN and BOT_KIND (crypto, welcome or combined).")
    if role in ("welcome", "combined") and not (video and signup.startswith("https://") and name):
        raise SystemExit("Configure VIDEO_URL, SIGNUP_URL (HTTPS), and WELCOME_NAME.")
    db = os.environ.get("DATABASE_PATH", f"{role}.sqlite3")
    os.makedirs(os.path.dirname(os.path.abspath(db)), exist_ok=True)
    Bot(token, role, db, video, signup, name).run()

if __name__ == "__main__":
    main()
