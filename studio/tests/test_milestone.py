"""「あと◯人」の人数の入れかえ。"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import milestone as M  # noqa: E402
import threads as T  # noqa: E402

T.log = lambda *a, **k: None
AT = T.parse_time("2026-12-29T19:35:00+09:00")


def item(**k):
    return {"id": "a", "status": "承認済み", "time": "2026-12-29T20:00:00+09:00", "parts": ["古い"], "checked_on": "x",
            "count_tpl": {"text": "今{threads}人、あと{threads_left}人", "reached": "{threads}人に届きました", "goal": {"threads": 350}}, **k}


class MilestoneTest(unittest.TestCase):
    def test_fill(self):
        it = item()
        M.fill([it], AT, lambda: {"threads": 338, "room": None})
        self.assertEqual((it["parts"][0], it["checked_on"]), ("今338人、あと12人", "2026-12-29"))

    def test_reached(self):
        it = item()
        M.fill([it], AT, lambda: {"threads": 351})
        self.assertEqual(it["parts"][0], "351人に届きました")

    def test_unread_is_held(self):
        it = item()
        M.fill([it], AT, lambda: {"threads": None})
        self.assertNotIn("checked_on", it)
        self.assertTrue(T.needs_number_check({**it, "parts": ["フォロワー335人"]}, "2026-12-29"))

    def test_count_tpl_is_always_guarded(self):
        self.assertTrue(T.needs_number_check(item(parts=["Threads 500人（今335人）"]), "2026-12-29"))

    def test_split_into_parts(self):
        it = item()
        it["count_tpl"] = {"text": "今{threads}人" + M.SPLIT + "あと{threads_left}人", "reached": "届いた" + M.SPLIT + "ありがとう",
                           "goal": {"threads": 350}}
        for n, want in ((338, ["今338人", "あと12人"]), (339, ["今339人", "あと11人"]), (351, ["届いた", "ありがとう"])):
            M.fill([it], AT, lambda: {"threads": n})
            self.assertEqual(it["parts"], want)

    def test_count_video(self):
        it = item(count_video=True, count_now={"threads": 336})
        M.fill([it], AT, lambda: {"threads": 338}, lambda i: 339)
        self.assertEqual((it["parts"][0], it["count_now"]["threads"]), ("今339人、あと11人", 339))
        M.fill([it], AT, lambda: {"threads": 340}, lambda i: 1 / 0)  # 作れない時は、前の動画の人数にそろえる
        self.assertEqual(it["parts"][0], "今339人、あと11人")

    def test_not_yet(self):
        self.assertEqual(M.fill([item()], AT - timedelta(hours=5), lambda: 1 / 0), [])


if __name__ == "__main__":
    unittest.main()
