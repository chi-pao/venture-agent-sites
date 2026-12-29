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


if __name__ == "__main__":
    unittest.main()
