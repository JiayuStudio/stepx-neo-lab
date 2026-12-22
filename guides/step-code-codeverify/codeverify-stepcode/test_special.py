"""Integration fixtures only. No fixture or expected result ships in the plugin."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import portable as cv

BILL = dict(kind="time_billing", block_minutes=30, block_price=10,
            minimum_minutes=30, night_start="22:00", night_end="06:00", night_multiplier=1.5)
SOLVED = ["#####", "#@$.#", "#####"]
STUCK = ["#####", "#$@.#", "#####"]


def statement(amount):
    return {"records": [{"start": "2026-11-20 21:50", "end": "2026-11-20 22:21", "amount": amount}],
            "total": amount}


def cases():
    yield {"levels": ["intro", "act"]}, None, "pass", "json"
    yield statement(11), None, "pass", "json"
    yield {"levels": [SOLVED]}, None, "pass", "sokoban"
    yield {"levels": [STUCK]}, None, "fail", "sokoban"
    yield {"levels": [SOLVED]}, {"kind": "sokoban", "level_count": 3}, "fail", "sokoban"
    yield statement(20), BILL, "fail", "time_billing"
    yield statement(25), BILL, "pass", "time_billing"


class SpecialTests(unittest.TestCase):
    def setUp(self):
        local = tempfile.TemporaryDirectory()
        self.addCleanup(local.cleanup)
        self.file = Path(local.name) / "result.json"

    def verify(self, raw, rules=None):
        self.file.write_bytes(raw)
        result = cv.run([str(self.file)], rules)
        self.assertEqual(self.file.read_bytes(), raw)
        return result["items"][0]

    def test_live_dispatch_and_evidence(self):
        for data, rules, status, kind in cases():
            with self.subTest(kind=kind, status=status):
                item = self.verify(json.dumps(data).encode(), rules)
                self.assertEqual(item["status"], status, item)
                details = item["details"]
                self.assertEqual(details["check"], kind)
                self.assertEqual(details["technical_pass"], status == "pass")
                if status == "fail":
                    self.assertTrue(item["issues"])
                if kind == "sokoban" and status == "pass":
                    self.assertEqual(details["levels"][0]["moves"], "R")
                if kind == "time_billing":
                    self.assertEqual(float(details["records"][0]["expected"]), 25)

    def test_ordinary_json_and_incorrect_rules(self):
        for obj in (None, True, 42, {}, "document", [], {"rows": [1, 2]}, {"levels": [{}]}):
            self.assertEqual(self.verify(json.dumps(obj).encode())["details"]["check"], "json")
        for rules in ({"kind": ["sokoban"]}, {"kind": "other"}, {"kind": "time_billing", "bad": 3},
                      {"level_count": 2}, {"kind": "sokoban", "block_price": 3}):
            self.assertEqual(self.verify(b"{}", rules)["status"], "unsupported")
        self.assertNotEqual(self.verify(b'{"n": 1}', {"kind": "time_billing"})["status"], "pass")
        self.assertEqual(self.verify(b'{"total":1,"total":2}', BILL)["status"], "unsupported")
        for broken in (b'{', b'NaN', b'{"amount": Infinity}'):
            self.assertEqual(self.verify(broken)["status"], "fail")

    def test_unchanged_format_limits(self):
        self.assertEqual(self.verify(b" " * (2 * 1024**2) + b"[]")["status"], "unsupported")
        self.file = self.file.with_suffix(".jsonl")
        self.assertEqual(self.verify(b"{}\n[]\n")["status"], "pass")
        self.assertEqual(self.verify(b"{}\n[]\n", BILL)["status"], "unsupported")


if __name__ == "__main__":
    unittest.main()
