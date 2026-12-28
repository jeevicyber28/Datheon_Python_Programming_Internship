import csv
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "task1_hangman"))
sys.path.insert(0, str(ROOT / "task2_stock_tracker"))
sys.path.insert(0, str(ROOT / "task3_file_organizer"))
sys.path.insert(0, str(ROOT / "task4_chatbot"))

import hangman  # noqa: E402
from portfolio import Holding, PortfolioTracker  # noqa: E402
from organizer import get_unique_destination, organize_directory  # noqa: E402
from chatbot import RuleBasedChatbot  # noqa: E402


class TestHangman(unittest.TestCase):
    def test_masking_and_completion(self):
        self.assertEqual(hangman.get_masked_word("PYTHON", {"P", "O"}), "P _ _ _ O _")
        self.assertFalse(hangman.is_word_guessed("PYTHON", {"P", "O"}))
        self.assertTrue(hangman.is_word_guessed("PYTHON", set("PYTHON")))
        self.assertTrue(hangman.is_word_guessed("python", set("PYTHON")))
        self.assertEqual(hangman.get_masked_word("python", {"p", "o"}), "P _ _ _ O _")

        with tempfile.TemporaryDirectory() as tmp:
            wl = Path(tmp) / "words.txt"
            wl.write_text("café\npython\n", encoding="utf-8")
            self.assertEqual(hangman.load_word_list(str(wl)), ["PYTHON"])

    def test_validate_guess_rules(self):
        ok, msg = hangman.validate_guess("a", set())
        self.assertTrue(ok)
        self.assertEqual(msg, "")

        ok_dup, _ = hangman.validate_guess("A", {"A"})
        self.assertFalse(ok_dup)

        ok_dup_lower, _ = hangman.validate_guess("A", {"a"})
        self.assertFalse(ok_dup_lower)

        ok_none, _ = hangman.validate_guess(None, set())
        self.assertFalse(ok_none)

        ok_num, _ = hangman.validate_guess("5", set())
        self.assertFalse(ok_num)

        ok_multi, _ = hangman.validate_guess("ab", set())
        self.assertFalse(ok_multi)

        ok_non_ascii, _ = hangman.validate_guess("é", set())
        self.assertFalse(ok_non_ascii)

    def test_load_word_list_from_file_and_fallback(self):
        words = hangman.load_word_list(str(ROOT / "task1_hangman" / "words.txt"))
        self.assertGreater(len(words), 0)
        self.assertTrue(all(w.isupper() and w.isalpha() for w in words))

        fallback = hangman.load_word_list(str(ROOT / "task1_hangman" / "missing_words.txt"))
        self.assertEqual(fallback, hangman.FALLBACK_WORDS)


class TestPortfolioTracker(unittest.TestCase):
    def test_holding_and_weighted_average(self):
        tracker = PortfolioTracker(str(ROOT / "task2_stock_tracker" / "sp500_tickers.csv"))
        tracker.add_holding("AAPL", 10, 150.0, current_price=180.0)
        h = tracker.add_holding("AAPL", 10, 170.0, current_price=180.0)
        self.assertEqual(h.shares, 20.0)
        self.assertAlmostEqual(h.buy_price, 160.0)
        self.assertAlmostEqual(h.profit_loss, 400.0)

        tracker.update_price("AAPL", 200.0)
        summary = tracker.get_summary_metrics()
        self.assertAlmostEqual(summary["total_invested"], 3200.0)
        self.assertAlmostEqual(summary["total_market_value"], 4000.0)
        self.assertAlmostEqual(summary["total_profit_loss_pct"], 25.0)

        self.assertTrue(tracker.remove_holding("AAPL"))
        self.assertFalse(tracker.remove_holding("AAPL"))

    def test_export_summary_csv(self):
        tracker = PortfolioTracker()
        tracker.add_holding("MSFT", 2, 300.0, current_price=330.0)
        with tempfile.TemporaryDirectory() as tmp:
            out_csv = os.path.join(tmp, "summary.csv")
            tracker.export_summary_csv(out_csv)
            with open(out_csv, "r", encoding="utf-8") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[0][1], "Symbol")
            self.assertEqual(rows[1][1], "MSFT")
            self.assertEqual(rows[-1][1], "PORTFOLIO_TOTAL")

    def test_portfolio_rejects_invalid_inputs_and_handles_bom_csv(self):
        tracker = PortfolioTracker()
        self.assertEqual(tracker.get_summary_metrics()["total_profit_loss_pct"], 0.0)
        with self.assertRaises(ValueError):
            tracker.add_holding("", 5, 100.0)
        with self.assertRaises(ValueError):
            tracker.add_holding("AAPL", 0, 100.0)
        with self.assertRaises(ValueError):
            tracker.add_holding("AAPL", True, 100.0)
        with self.assertRaises(ValueError):
            tracker.add_holding("AAPL", -2, 100.0)
        with self.assertRaises(ValueError):
            tracker.add_holding("AAPL", 2, -10.0)
        tracker.add_holding("AAPL", 2, 100.0)
        with self.assertRaises(ValueError):
            tracker.update_price("AAPL", -1.0)
        with self.assertRaises(ValueError):
            Holding("AAPL", 1, False)

        with tempfile.TemporaryDirectory() as tmp:
            bad_csv = Path(tmp) / "market.csv"
            bad_csv.write_text("Symbol,Price\nGOOD,123.5\nNEG,-50\nNAN,nan\nINF,inf\n", encoding="utf-8-sig")
            tracker.load_market_prices(str(bad_csv))
            self.assertEqual(tracker.market_prices, {"GOOD": 123.5})


class TestFileOrganizer(unittest.TestCase):
    def test_dry_run_and_collision_handling(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "notes.txt").write_text("hello", encoding="utf-8")
            (base / "photo.png").write_bytes(b"png")
            (base / "unknown.xyz").write_text("misc", encoding="utf-8")

            dry = organize_directory(str(base), dry_run=True)
            self.assertEqual(dry["total"], 3)
            self.assertTrue((base / "notes.txt").exists())

            (base / "Documents").mkdir()
            (base / "Documents" / "notes.txt").write_text("existing", encoding="utf-8")
            unique = get_unique_destination(base / "Documents", "notes.txt")
            self.assertEqual(unique.name, "notes_1.txt")
            safe_dest = get_unique_destination(base / "Documents", "../escaped.txt")
            self.assertEqual(safe_dest.parent, base / "Documents")

            with self.assertRaises(ValueError):
                get_unique_destination(base / "Documents", "..")
            with self.assertRaises(ValueError):
                get_unique_destination(base / "Documents", "")

            real = organize_directory(str(base), dry_run=False)
            self.assertEqual(real["errors"], 0)
            self.assertTrue((base / "Documents" / "notes_1.txt").exists())
            self.assertTrue((base / "Images" / "photo.png").exists())
            self.assertTrue((base / "Others" / "unknown.xyz").exists())

    def test_organizer_rejects_missing_directory(self):
        with self.assertRaises(ValueError):
            organize_directory(str(ROOT / "nonexistent_sandbox_dir"))


class TestChatbot(unittest.TestCase):
    def test_intent_matching_and_malformed_shapes(self):
        bot = RuleBasedChatbot(str(ROOT / "task4_chatbot" / "intents.json"))
        tag, resp = bot.match_intent("Hi there!")
        self.assertIsNotNone(tag)
        self.assertTrue(len(resp) > 0)

        fb_tag, _ = bot.match_intent("zzzzqwertyuiop_unmatched_phrase")
        self.assertEqual(fb_tag, "fallback")

        self.assertTrue(bot.is_exit_command("exit", "bye"))
        self.assertTrue(bot.is_exit_command(None, "quit"))
        self.assertFalse(bot.is_exit_command("greeting", "hello"))

        tag_empty, msg_empty = bot.match_intent("   !!!   ")
        self.assertIsNone(tag_empty)
        self.assertIn("Please type", msg_empty)
        self.assertEqual(bot.normalize_input(None), "")
        self.assertFalse(bot.is_exit_command(None, None))
        bot.intents = [
            "bad-entry",
            {"tag": "bad", "patterns": ["[unclosed", 123], "responses": ["nope"]},
            {"tag": "ok", "patterns": [r"\bping\b"], "responses": ["pong"]},
        ]
        self.assertEqual(bot.match_intent("ping"), ("ok", "pong"))

        with tempfile.TemporaryDirectory() as tmp:
            bom_json = Path(tmp) / "intents.json"
            bom_json.write_text('{"intents": [{"tag": "hi", "patterns": ["\\\\bhello\\\\b"], "responses": ["yo"]}]}', encoding="utf-8-sig")
            bom_bot = RuleBasedChatbot(str(bom_json))
            self.assertEqual(bom_bot.match_intent("hello"), ("hi", "yo"))


if __name__ == "__main__":
    unittest.main()
