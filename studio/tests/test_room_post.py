import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import room_post as R  # noqa: E402


class LeftNowTest(unittest.TestCase):
    def test_catch_up_ignores_slot_but_keeps_day_max(self):
        now = datetime(2026, 12, 10, 17, 30)
        items = [{"why": "／ 12/10 17時 ROOM に掲載"}] * 2 + [{"why": "／ 12/10 9時 ROOM に掲載"}] * 7
        self.assertEqual(R.left_now(items, now), 0)
        self.assertEqual(R.left_now(items, now, catch_up=True), 1)
        self.assertEqual(R.left_now(items + [{"why": "／ 12/10 18時 ROOM に掲載"}], now, catch_up=True), 0)


if __name__ == "__main__":
    unittest.main()
