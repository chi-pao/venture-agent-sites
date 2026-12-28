import sys
import unittest
from unittest import mock
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import room_post as R  # noqa: E402


class LeftNowTest(unittest.TestCase):
    def test_catch_up_ignores_slot_but_keeps_day_max(self):
        now = datetime(2026, 12, 10, 17, 30)
        items = [{"why": "／ 12/10 17時 ROOM に掲載"}] * 1 + [{"why": "／ 12/10 9時 ROOM に掲載"}] * 1
        self.assertEqual(R.left_now(items, now), 0)
        self.assertEqual(R.left_now(items, now, catch_up=True), 1)
        self.assertEqual(R.left_now(items + [{"why": "／ 12/10 18時 ROOM に掲載"}], now, catch_up=True), 0)


class ThreadsSameDayTest(unittest.TestCase):
    def test_threads_item_first(self):
        now = datetime(2026, 12, 20, 6)
        a = {"no": "M100", "name": "a", "itemcode": "s1:1", "item_url": "https://item.rakuten.co.jp/s1/1/"}
        b = {"no": "M331", "name": "b", "itemcode": "e-kit:ek-ssb", "item_url": "https://item.rakuten.co.jp/e-kit/ek-ssb/"}
        old = R.threads_today
        R.threads_today = lambda n: {"https://item.rakuten.co.jp/e-kit/ek-ssb"}
        try:
            self.assertEqual(R.pick([a, b], [a, b], now)["no"], "M331")
        finally:
            R.threads_today = old


class RateTest(unittest.TestCase):
    def test_one_good_rate_item_a_day(self):
        now = datetime(2027, 3, 3, 7, 10)
        mk = lambda no, name, rate, why="": {"no": no, "name": name, "rate": rate, "why": why, "itemcode": no + ":1", "item_url": "https://item.rakuten.co.jp/" + no + "/1/"}
        low, good, good2 = mk("M901", "時計", "3%"), mk("M902", "ラグ", "15%（画面）"), mk("M903", "カーテン", "20%")
        with mock.patch.object(R, "threads_today", return_value=set()):
            self.assertEqual(R.pick([low, good, good2], [low, good, good2], now)["no"], "M902")
            done = mk("M902", "ラグ", "15%", "／ 03/03 7時 ROOM に掲載")
            self.assertEqual(R.pick([low, good2], [low, done, good2], now)["no"], "M901")


class StockTest(unittest.TestCase):
    def test_reports_shortage(self):
        import post_watch as W
        now = datetime(2027, 1, 5, 7, 10)
        full = [{"status": "承認済み", "time": f"2027-01-{d:02d}T{s}:00+09:00"} for d in (6, 7, 8) for s in W.SLOTS]
        rooms = [{"status": "選んだ"}] * 9
        self.assertEqual(W.stock(full, rooms, now), [])
        out = W.stock(full[1:], rooms[:4] + [{"status": "選んだ", "from": "2027-02-01"}], now)
        self.assertIn("1/6の10時", out[0])
        self.assertIn("あと4個", out[1])


if __name__ == "__main__":
    unittest.main()


class TimeTestPlanTest(unittest.TestCase):
    def test_rotates_morning_noon_night(self):
        self.assertEqual(R.plan_name(datetime(2026, 12, 26, 8)), "朝")
        self.assertEqual(R.plan_name(datetime(2026, 12, 27, 8)), "昼")
        self.assertEqual(R.plan_name(datetime(2026, 12, 28, 8)), "夜")
        self.assertEqual(R.plan_name(datetime(2027, 1, 9, 8)), "")
        # 夜の日は、朝のうちは0個
        self.assertEqual(R.left_now([], datetime(2026, 12, 28, 9, 30)), 0)
        self.assertEqual(R.left_now([], datetime(2026, 12, 28, 20, 30)), 3)
        self.assertEqual(R.left_now([], datetime(2026, 12, 26, 7, 30)), 3)
