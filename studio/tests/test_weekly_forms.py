import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import weekly_forms as W


class WeeklyForms(unittest.TestCase):
    def test_only_new_posts(self):
        p = lambda day, t: {"text": f"taro\n楽天ROOM\n3日\n{t}\n120\n30", "time": day + "T01:00", "likes": 120, "replies": 30, "source": "検索:楽天ROOM", "link": day}
        got = W.recent_others({1: p("2026-11-20", "古い投稿"), 2: p("2026-12-25", "新しい投稿")}, "2026-12-22")
        self.assertEqual([r["text"] for r in got], ["新しい投稿"])

    def test_to_fix(self):
        it = lambda i, t, **k: dict({"id": i, "status": "承認済み", "kind": W.T.TEXT_KIND, "parts": [t], "time": "2026-12-30T12:00"}, **k)
        got = W.to_fix([it("長い", "つながりたい" + "あ" * 150), it("よい", "仲間とつながりたい"), it("言葉なし", "寒いですね"), it("候補", "寒い", status="候補")])
        self.assertEqual({g[0] for g in got}, {"長い", "言葉なし"})

    def test_patterns(self):
        it = lambda k, day, v, l: {"pattern": k, "status": "投稿済み", "posted_at": day + "T12:00", "parts": ["あ"], "metrics": {"views": v, "likes": l}}
        got = W.patterns([it("A", "2026-12-20", 10, 1), it("B", "2026-12-20", 30, 5), it("B", "2026-12-25", 900, 90)], "2026-12-28")
        self.assertEqual([(g[0], g[1], g[2]) for g in got], [("B", 1, 30), ("A", 1, 10)])


if __name__ == "__main__":
    unittest.main()
