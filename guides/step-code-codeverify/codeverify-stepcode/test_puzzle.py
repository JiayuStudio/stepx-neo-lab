"""Independent move replay and boundary tests. Uses no game engine or model."""
import unittest
from unittest.mock import patch
import puzzle_check as p

SIMPLE = ["#####", "#@$.#", "#####"]
RAGGED = ["  #####", "  # . #  ", "  # $ #", "  #  @# ", "  #####", ""]
TWO = ["########", "# .  . #", "# $  $ #", "#   @  #", "########"]
DEAD = ["#####", "#$@.#", "#####"]
KIND = {"kind": "sokoban"}


class TestPuzzle(unittest.TestCase):
    def check_replay(self, board, row):
        cells = {(x, y): c for y, line in enumerate(board) for x, c in enumerate(line)}
        boxes = {v for v, c in cells.items() if c in "$*"}
        goals = {v for v, c in cells.items() if c in ".*+"}
        (pos,) = [v for v, c in cells.items() if c in "@+"]
        pushes = 0
        self.assertEqual(row["status"], "solved")
        self.assertEqual(row["steps"], len(row["moves"]))
        for letter in row["moves"]:
            dx, dy = {"U": (0,-1), "D": (0,1), "L": (-1,0), "R": (1,0)}[letter]
            pos = (pos[0]+dx, pos[1]+dy)
            self.assertNotEqual(cells.get(pos, "#"), "#")
            if pos in boxes:
                target = (pos[0]+dx, pos[1]+dy)
                self.assertNotIn(target, boxes)
                self.assertNotEqual(cells.get(target, "#"), "#")
                boxes.remove(pos)
                boxes.add(target)
                pushes += 1
        self.assertEqual(boxes, goals)
        self.assertEqual(pushes, row["pushes"])

    def test_replay(self):
        boards = [SIMPLE, RAGGED, TWO, ["#####", "#@* #", "#####"],
                  ["######", "# $+ #", "#    #", "######"]]
        info = p.inspect_data(boards, {})
        self.assertEqual(info["status"], "pass", info)
        self.assertTrue(info["details"]["technical_pass"])
        for board, row in zip(boards, info["details"]["levels"]):
            self.check_replay(board, row)
        self.assertEqual(info["details"]["levels"][0]["moves"], "R")
        self.assertEqual(info["details"]["levels"][3]["steps"], 0)

    def test_nested_and_count(self):
        data = {"levels": [{key: SIMPLE} for key in ("map", "board", "grid", "rows")]}
        self.assertTrue(p.recognizes(data))
        self.assertEqual(p.inspect_data(data, dict(KIND, level_count=4))["status"], "pass")
        self.assertEqual(p.inspect_data(data, dict(KIND, level_count=3))["status"], "fail")
        self.assertEqual(p.inspect_data(data, dict(KIND, level_count=True))["status"], "unsupported")

    def test_exhausted(self):
        report = p.inspect_data([DEAD, SIMPLE], {})
        self.assertEqual(report["status"], "fail")
        self.assertEqual(report["details"]["levels"][0]["status"], "unsolvable")
        self.assertEqual(report["details"]["solved"], 1)
        self.assertEqual(set(report["issues"][0]), {"expected", "actual", "next"})

    def test_format_and_void(self):
        for board in (["#####","#@@$#","#####"], ["####","#@.#","####"], ["@$!."], [None]):
            report = p.inspect_data([board], KIND)
            self.assertEqual(report["details"]["levels"][0]["status"], "invalid")
        for item in (["#####","#@$.", "#####"], {"map": SIMPLE, "grid": DEAD}):
            self.assertEqual(p.inspect_data([item], KIND)["status"], "review")
        for foreign in (None, [], {}, ["@$."], {"levels":[["abc"]]}, [["###", "#@#", "###"]]):
            self.assertFalse(p.recognizes(foreign))
            self.assertEqual(p.inspect_data(foreign, {})["status"], "unsupported")

    def test_limits_are_not_unsolvable(self):
        for name, value, board in (("MAX_STATES", 1, DEAD), ("TOTAL_SECONDS", 0, SIMPLE),
                                   ("MAX_MOVES", 0, SIMPLE), ("LEVEL_SECONDS", 0, SIMPLE),
                                   ("TOTAL_MOVES", 0, SIMPLE), ("MAX_CELLS", 4, SIMPLE)):
            with patch.object(p, name, value):
                report = p.inspect_data([board], KIND)
                self.assertEqual(report["status"], "review", name)
                self.assertFalse(report["details"]["technical_pass"])
                self.assertEqual(report["details"]["unsolvable"], 0)
        self.assertEqual(p.inspect_data([SIMPLE] * (p.MAX_LEVELS+1), KIND)["status"], "review")


if __name__ == "__main__":
    unittest.main()
