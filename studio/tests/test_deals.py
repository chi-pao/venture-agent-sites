import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import deals as D  # noqa: E402

J = D.JST


def post(i, t, title="紹介"):
    return {"id": i, "status": "承認済み", "time": t.isoformat(), "title": title, "parts": ["a"],
            "product": {"item_url": "u" + i}}


class SwapTest(unittest.TestCase):
    def setUp(self):
        D.log = lambda e: None
        self.now = datetime(2026, 12, 13, 8, tzinfo=J)

    def deal(self, ids, end):
        def read(url):
            if url[1:] in ids:
                return {"price": 1, "point_rate": 5, "point_start": self.now - timedelta(days=1), "point_end": end}
            return {"price": 1, "point_rate": None, "point_start": None, "point_end": None}
        return read

    def test_moves_deal_to_day_five(self):
        a = post("A", datetime(2026, 12, 14, 10, tzinfo=J))
        b = post("B", datetime(2026, 12, 15, 10, tzinfo=J))
        c = post("C", datetime(2026, 12, 18, 21, tzinfo=J))
        n = D.swap([a, b, c], self.now, read=self.deal({"C"}, datetime(2026, 12, 19, tzinfo=J)))
        self.assertEqual(n, 1)
        self.assertTrue(c["time"].startswith("2026-12-15T10"))
        self.assertTrue(b["time"].startswith("2026-12-18T21"))
        self.assertEqual(a["time"][:13], "2026-12-14T10")

    def test_keeps_christmas_before_25(self):
        b = post("B", datetime(2026, 12, 20, 10, tzinfo=J), "クリスマスの飾り")
        c = post("C", datetime(2026, 12, 26, 21, tzinfo=J))
        n = D.swap([b, c], self.now, read=self.deal({"C"}, datetime(2026, 12, 27, tzinfo=J)))
        self.assertEqual(n, 0)

    def test_no_swap_outside_deal_period(self):
        b = post("B", datetime(2026, 12, 14, 10, tzinfo=J))
        c = post("C", datetime(2026, 12, 18, 21, tzinfo=J))
        start = datetime(2026, 12, 16, tzinfo=J)
        read = lambda u: ({"price": 1, "point_rate": 5, "point_start": start, "point_end": datetime(2026, 12, 19, tzinfo=J)}
                          if u == "uC" else {"price": 1, "point_rate": None, "point_start": None, "point_end": None})
        self.assertEqual(D.swap([b, c], self.now, read=read), 0)


if __name__ == "__main__":
    unittest.main()
