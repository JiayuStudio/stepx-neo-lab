"""Small offline acceptance tests. No user setup or live agent required."""
from pathlib import Path
import os
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import portable as cv


class LocalChecks(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = Path(t.name).resolve()
        self.folder = self.base / "inbox"
        self.folder.mkdir()
        self.box = cv.write_box(self.folder / "box.stl")
        self.data = self.folder / "ok.json"
        self.data.write_bytes(b'{"n": 1}')

    def test_tolerance_and_unit(self):
        for field in ("unit", "size_mm", "tolerance_mm"):
            incomplete = dict(cv.BOX_RULES)
            del incomplete[field]
            item = cv.run([str(self.box)], incomplete)["items"][0]
            self.assertEqual(item["status"], "review")
            self.assertFalse(item["details"]["technical_pass"])
        self.assertEqual(cv.run([str(self.box)], {"typo": 1})["status"], "unsupported")

    def test_one_target_for_rules(self):
        self.assertEqual(cv.run([str(self.box)] * 2, cv.BOX_RULES)["status"], "unsupported")
        self.assertEqual(cv.run([str(self.box)] * 9)["status"], "unsupported")

    def test_office(self):
        for ext in ("xlsx", "pptx"):
            f = self.folder / ("test." + ext)
            for opts in ({}, {"strict": True}, {"absolute": True}):
                cv.fixture(f, ext, **opts)
                self.assertEqual(cv.run([str(f)])["status"], "pass")
            for field in ("broken", "external", "xml_error", "bad_id", "bad_type", "wrong_root"):
                cv.fixture(f, ext, **{field: True})
                self.assertEqual(cv.run([str(f)])["status"], "fail")

    def test_no_execution(self):
        p = self.folder / "example.py"
        p.write_text("raise AssertionError('should never run')")
        self.assertEqual(cv.run([str(p)])["status"], "pass")
        p.write_text("if")
        self.assertEqual(cv.run([str(p)])["status"], "fail")

    @unittest.skipUnless(os.name == "posix", "Directory descriptors required")
    def test_scope(self):
        fd = os.open(self.folder, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        def check(name):
            return cv.run([str(name)], scope=(self.folder, fd))["status"]
        self.assertEqual(check("ok.json"), "pass")
        self.assertEqual(check(self.data), "pass")
        other = self.base / "other.json"
        other.write_bytes(b"{}")
        (self.folder/"link.json").symlink_to(other)
        (self.folder/"parent").symlink_to(self.base)
        (self.folder/"two.json").hardlink_to(other)
        for name in ("secret.json", ".hidden.json", "accounts.txt"):
            (self.folder/name).write_bytes(b"{}")
        for name in ("secret.json", ".hidden.json", "accounts.txt", other, "../other.json",
                     "link.json", "parent/other.json", "two.json", "missing.json"):
            self.assertEqual(check(name), "unsupported")


if __name__ == "__main__":
    unittest.main()
