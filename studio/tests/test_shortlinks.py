import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shortlinks as S

LONG = "https://hb.afl.rakuten.co.jp/ichiba/x/?pc=https%3A%2F%2Fitem.rakuten.co.jp%2Fshop%2Fa1%2F&link_type=hybrid_url"


class T(unittest.TestCase):
    def test_targets_and_fix(self):
        items = [{"id": "1", "status": "承認済み", "parts": ["つかみ", f"PR｜楽天市場\n{LONG}\n※"],
                  "product": {"url": LONG}},
                 {"id": "2", "status": "投稿済み", "parts": [LONG]}]
        self.assertEqual(S.targets(items), {"https://item.rakuten.co.jp/shop/a1/"})
        n = S.fix_items(items, {"https://item.rakuten.co.jp/shop/a1/": "https://a.r10.to/abc"})
        self.assertEqual(n, 1)  # 投稿済みはさわらない
        self.assertEqual(items[1]["parts"][0], LONG)
        self.assertIn("https://a.r10.to/abc\n※", items[0]["parts"][1])
        self.assertEqual(items[0]["product"]["url"], "https://a.r10.to/abc")
        self.assertIn("changed_at", items[0])

    def test_unknown_link_stays(self):
        items = [{"id": "1", "status": "候補", "parts": [LONG]}]
        self.assertEqual(S.fix_items(items, {}), 0)
        self.assertEqual(items[0]["parts"][0], LONG)


if __name__ == "__main__":
    unittest.main()
