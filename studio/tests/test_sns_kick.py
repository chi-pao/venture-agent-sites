"""YouTube などの予約も、時間が来たら1回だけ合図する。"""
import json, sys, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import art_worker as A


class SnsKick(unittest.TestCase):
    def test_kick(self):
        sent, st = [], {}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "posts.json"
            f.write_text(json.dumps([{"id": "X", "at": "2026-12-30T18:00:00+09:00", "approved": "OK"},
                                     {"id": "Y", "at": "2026-12-30T18:00:00+09:00", "approved": ""}]), encoding="utf-8")
            old = A.SNS_POSTS, A.dispatch, A.load_state, A.save_state, A.log
            A.SNS_POSTS, A.dispatch, A.load_state, A.save_state, A.log = f, sent.append, lambda: st, lambda s: None, lambda m: None
            try:
                t = datetime(2026, 12, 30, 18, 1)
                self.assertEqual(A.sns_kick(t - timedelta(minutes=5)), [])
                self.assertEqual(A.sns_kick(t), ["X"])
                self.assertEqual(A.sns_kick(t + timedelta(minutes=5)), [])
                self.assertEqual(A.sns_kick(t + timedelta(minutes=10)), ["X"])
                self.assertEqual(A.sns_kick(t + timedelta(minutes=20)), [])
            finally:
                A.SNS_POSTS, A.dispatch, A.load_state, A.save_state, A.log = old
        self.assertEqual(sent, ["sns-autopost.yml"] * 2)


if __name__ == "__main__":
    unittest.main()
