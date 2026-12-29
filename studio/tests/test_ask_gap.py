import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import post_watch as W
import threads as T

NOW = T.parse_time("2026-12-29T22:00:00+09:00")


def it(i, t, **k):
    return {"id": i, "status": "承認済み", "time": f"2026-12-30T{t}:00+09:00", **k}


class AskGap(unittest.TestCase):
    def test_too_close(self):
        self.assertEqual(len(W.ask_gap([it("a", "20:00", count_tpl={"text": ""}), it("b", "21:00")], NOW)), 1)
        self.assertEqual(len(W.ask_gap([it("a", "20:00", ask_follow=True), it("b", "21:00")], NOW)), 1)

    def test_ok(self):
        self.assertEqual(W.ask_gap([it("b", "20:00"), it("a", "21:00", ask_follow=True)], NOW), [])
        self.assertEqual(W.ask_gap([it("a", "18:00", ask_follow=True), it("b", "20:00")], NOW), [])


if __name__ == "__main__":
    unittest.main()
