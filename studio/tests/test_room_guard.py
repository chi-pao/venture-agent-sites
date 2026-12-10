import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import room_guard as G  # noqa: E402


def it(no, status):
    return {"no": no, "status": status, "name": no}


class RoomGuardTest(unittest.TestCase):
    def test_lost_finds_rollback_and_missing(self):
        before = [it("M1", "選んだ"), it("M2", "見送り"), it("M3", "候補"), it("M4", "掲載済み")]
        after = [it("M1", "候補"), it("M2", "見送り"), it("M3", "候補")]
        self.assertEqual(sorted(G.lost(before, after)), ["M1", "M4"])

    def test_repair_keeps_later_progress(self):
        damaged = {"M1": it("M1", "選んだ"), "M4": it("M4", "掲載済み"), "M5": it("M5", "選んだ")}
        current = [it("M1", "候補"), it("M5", "掲載済み"), it("M9", "候補")]
        fixed = G.repair(current, damaged)
        self.assertEqual(sorted(fixed), ["M1", "M4"])
        self.assertEqual([(x["no"], x["status"]) for x in current],
                         [("M1", "選んだ"), ("M4", "掲載済み"), ("M5", "掲載済み"), ("M9", "候補")])


if __name__ == "__main__":
    unittest.main()
