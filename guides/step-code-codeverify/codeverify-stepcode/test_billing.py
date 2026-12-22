"""Synthetic rule and boundary checks, no I/O and no external services."""
from pathlib import Path
import copy
from decimal import Decimal, localcontext
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from billing_check import inspect_data, MAX_BLOCKS, MAX_RECORDS, MAX_ISSUES


class BillingChecks(unittest.TestCase):
    def setUp(self):
        self.rules = dict(kind="time_billing", block_minutes=25, block_price="3.20",
                          minimum_minutes=0, night_start="21:40", night_end="04:10",
                          night_multiplier=1.25)

    @staticmethod
    def row(a, b, value):
        return dict(start="2024-02-29 " + a, end="2024-02-29T" + b, amount=value)

    def check(self, data, status="pass", **overrides):
        original = copy.deepcopy(data)
        rules = self.rules | overrides
        saved = rules.copy()
        r = inspect_data(data, rules)
        self.assertEqual(r["status"], status, r)
        self.assertIs(r["details"]["technical_pass"], status == "pass")
        self.assertEqual(bool(r["issues"]), status != "pass")
        self.assertLessEqual(len(r["issues"]), MAX_ISSUES)
        for problem in r["issues"]:
            self.assertTrue({"expected","actual","next"} <= problem.keys())
        self.assertEqual(data, original)
        self.assertEqual(rules, saved)
        json.dumps(r, ensure_ascii=False, allow_nan=False)
        return r["details"]

    def test_boundary_is_block_start(self):
        data = [self.row("21:39","21:41","3.20"), self.row("21:40","21:41",4),
                self.row("04:09","04:34",4.0), self.row("04:10","04:36",6.4)]
        d = self.check(dict(records=data, total=17.6))
        self.assertEqual([s["night_blocks"] for s in d["records"]], [0,1,1,0])
        self.assertEqual([s["blocks"] for s in d["records"]], [1,1,1,2])
        self.assertTrue(d["total_matched"])

    def test_partial_or_minimum_extends_into_night(self):
        row = self.row("21:20","21:21",7.2)
        d = self.check([row], minimum_minutes=26)
        self.assertEqual(d["records"][0]["minutes"], 1)
        self.assertEqual(d["records"][0]["night_blocks"], 1)
        self.check([row], "fail", minimum_minutes=25)
        self.check([self.row("21:20","21:46",7.2)])

    def test_midnight_and_multiple_dates(self):
        row = dict(start="2024-02-29 23:59", end="2024-03-01 00:25", amount=8)
        self.check([row])
        day = dict(start="2024-02-28 00:00", end="2024-03-01 00:00", amount=56)
        d = self.check([day], block_minutes=60, block_price=1, night_start="03:00",
                       night_end="07:00", night_multiplier=2)
        self.assertEqual(d["records"][0]["night_blocks"],8)

    def test_round_once_per_row_before_total(self):
        row = self.row("01:20","01:45","0.03")
        opt = dict(block_price=Decimal("0.02"))
        with localcontext() as c:
            c.prec=1
            self.check(dict(records=[row,row],total="0.06"), **opt)
            self.check(dict(records=[row,row],total="0.05"), "fail", **opt)
            self.check([self.row("01:20","02:10",0.05)], **opt)

    def test_row_total_and_independent_errors(self):
        rows = [self.row("12:00","12:01",3), self.row("12:00","12:01","3.40")]
        d = self.check(dict(records=rows,total=6.4), "fail")
        self.assertEqual((d["mismatches"], d["total_matched"]), (2,True))
        self.check(dict(records=[self.row("12:00","12:01",3.2)], total=7), "fail")
        self.check(dict(records=[self.row("12:00","12:01",3.2)], total=None), "review")
        self.check(rows+[{}], "fail")

    def test_missing_fields_never_imply_a_default(self):
        row=self.row("07:30","07:31",3.2)
        for key in self.rules:
            incomplete=self.rules.copy()
            del incomplete[key]
            self.assertEqual(inspect_data([row],incomplete)["status"], "review")
        for key in row:
            self.check([{k:v for k,v in row.items() if k != key}],"review")
        self.check([], "review")
        self.check({}, "review")
        self.check([row],"review",night_end=self.rules["night_start"])

    def test_bad_data(self):
        for rec in [self.row("12:00","12:00",3), self.row("12:00","11:00",3),
                    self.row("24:00","23:00",3), self.row("01:00:01","12:00",3),
                    self.row("01:00","12:00Z",3), self.row("01:00","12:00+08:00",3),
                    self.row("01:00","01:01",True), self.row("01:00","01:01",3.201),
                    self.row("01:00","01:01",-2), self.row("01:00","01:01","3+2"),
                    self.row("01:00","01:01",float("inf"))]:
            self.check([rec], "fail")

    def test_limits(self):
        row=self.row("12:00","12:01",3.2)
        for change in [dict(kind="other"),dict(night_start="3:01"),dict(block_minutes=True),
                       dict(minimum_minutes=-1),dict(night_multiplier="NaN"),dict(tax=1),
                       dict(block_price=10**80),dict(block_minutes=0),dict(block_price="8"*2000)]:
            self.check([row], "unsupported", **change)
        self.check([row]*(MAX_RECORDS+1),"unsupported")
        self.check([row],"unsupported",block_minutes=1, minimum_minutes=MAX_BLOCKS+1)
        self.check([row]*50,"fail",block_price="0.25")


if __name__ == "__main__":
    unittest.main()
