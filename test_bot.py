import tempfile
import unittest
import os
import time
from bot import Bot, INTERVAL, format_conversion

class TestBot(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "data.sqlite3")
        self.bot = Bot("test", "welcome", self.path, "video", "https://example.org", "Example")
        self.sent = []
        self.bot.send = lambda chat, text, keyboard=None: self.sent.append((chat, text))
    def tearDown(self):
        self.bot.db.close()
        self.temp.cleanup()
    def test_conversion(self):
        self.assertEqual(format_conversion("0.5 2000"), "1000.0")
        with self.assertRaises(ValueError):
            format_conversion("-1 2")
    def test_opt_in_and_stop(self):
        self.bot.reminders()
        self.assertEqual(self.sent, [])
        self.bot.set_subscription(12, True)
        self.bot.db.execute("UPDATE subscribers SET due=? WHERE chat=12", (int(time.time())-1,))
        self.bot.db.commit()
        self.bot.reminders()
        self.assertEqual(self.sent, [(12, "https://example.org")])
        due = self.bot.db.execute("SELECT due FROM subscribers WHERE chat=12").fetchone()[0]
        self.assertGreaterEqual(due, int(time.time())+INTERVAL-1)
        self.bot.set_subscription(12, False)
        self.assertIsNone(self.bot.db.execute("SELECT due FROM subscribers WHERE chat=12").fetchone())
    def test_persistence(self):
        self.bot.set_subscription(12, True)
        other = Bot("test", "welcome", self.path)
        self.assertIsNotNone(other.db.execute("SELECT due FROM subscribers WHERE chat=12").fetchone())
        other.db.close()

if __name__ == "__main__":
    unittest.main()
