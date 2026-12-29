"""まんが（comics）は1本目に、お店の写真は2本目に付くか。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import threads as T  # noqa: E402


class C:
    def __init__(self):
        self.got = []

    def create(self, text, reply_to, media, topic):
        self.got.append([m["url"] if isinstance(m, dict) else m for m in media or []])
        return str(len(self.got))

    def publish(self, cid):
        return cid


class ComicsTest(unittest.TestCase):
    def test_text_only(self):
        c, it = C(), {"id": "a", "kind": T.TEXT_KIND, "parts": ["あ"], "card": {"url": "https://x/old"}, "comics": [{"url": "https://x/1"}, {"url": "https://x/2"}]}
        T.post_item(c, it)
        self.assertEqual(c.got, [["https://x/1", "https://x/2"]])

    def test_product(self):
        c, it = C(), {"id": "b", "kind": "写真つき紹介", "parts": ["あ", "PR"], "card": {"url": "https://x/shop"}, "comics": [{"url": "https://x/1"}]}
        T.post_item(c, it)
        self.assertEqual(c.got, [["https://x/1"], ["https://x/shop"]])

    def test_not_ready(self):
        with self.assertRaises(T.ThreadsError):
            T.post_item(C(), {"id": "c", "kind": T.TEXT_KIND, "parts": ["あ"], "comics": [{"local": "a.jpg"}]})


if __name__ == "__main__":
    unittest.main()
