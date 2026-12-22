"""Local acceptance checks with a synthetic HOME. Never install dependencies."""
from pathlib import Path
import asyncio
import importlib.util
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import pack
import portable as cv
import project_scope as access


class ScopeTests(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        home = Path(private.name).resolve()
        self.home = home
        self.enterContext(patch.dict(os.environ, HOME=str(home)))
        self.lab = home / "CodeVerify-Lab"
        self.inbox = self.lab / "inbox"
        self.enterContext(patch.multiple(access, HOME=home, LAB=self.lab, INBOX=self.inbox))
        self.project = home / "Documents/Agent Work Space/work"
        self.project.mkdir(parents=True)
        self.name = "交付 1.json"
        self.file = self.project / self.name
        self.file.write_bytes(b'{"n":2}')
        py = self.lab / ".venv/bin/python"
        py.parent.mkdir(parents=True)
        py.write_text("#!/bin/sh\nexec " + shlex.quote(sys.executable) + ' "$@"\n')
        py.chmod(0o700)
        (self.lab / ".edition").write_text("codeverify-lab-0.5.0")
        self.prepare("--project", str(self.project))

    def prepare(self, *args, valid=True):
        result = subprocess.run([sys.executable, "-IB", str(ROOT / "prepare.py"), *args],
                                capture_output=True, timeout=8)
        self.assertEqual(result.returncode == 0, valid, result.stdout + result.stderr)

    def status(self, scope, *args):
        return cv.authorized_run([str(x) for x in args], {}, *scope)["status"]

    def test_default_project_revoke(self):
        self.assertEqual(list(self.inbox.iterdir()), [])
        self.assertEqual(list(self.project.iterdir()), [self.file])
        other = self.inbox / self.name
        other.write_bytes(b'{}')
        with access.approved() as scope:
            self.assertEqual(self.status(scope, self.name), "pass")
            self.assertEqual(self.status(scope, self.file), "pass")
            self.assertEqual(self.status(scope, other), "unsupported")
            self.assertEqual(self.status(scope, self.name, self.name), "unsupported")
            self.prepare("--revoke")
            self.assertEqual(self.status(scope, self.file), "unsupported")
        with access.approved() as inbox:
            self.assertEqual(self.status(inbox, self.file), "unsupported")
            self.assertEqual(self.status(inbox, other), "pass")
        self.prepare()
        with access.approved() as default:
            self.assertEqual(default[0], self.inbox)
        self.assertEqual(other.read_bytes(), b'{}')

    def test_invalid_roots_keep_previous_grant(self):
        hidden = self.home / "Projects/.old"
        unsafe = self.home / "Library/project"
        sensitive = self.project / "personal-token"
        writable = self.project / "public-write"
        for folder in [hidden, unsafe, sensitive, writable]:
            folder.mkdir(parents=True)
        writable.chmod(0o777)
        real = self.project / "new"
        real.mkdir()
        link = self.home / "Documents/link"
        link.symlink_to(self.project)
        for root in ["/", self.home, self.home / "Documents", self.project.parent, hidden,
                     self.inbox, self.lab, unsafe, sensitive, writable, link, link / "new", "relative"]:
            self.prepare("--project", str(root), valid=False)
        with access.approved() as scope:
            self.assertEqual(self.status(scope, self.name), "pass")

    def test_too_many_entries(self):
        with patch.object(access.os, "scandir") as scan:
            scan.return_value.__enter__.return_value = iter(range(4097))
            with self.assertRaises(ValueError):
                access.validate(self.project, project=True)

    def test_replaced_project_before_or_during_read(self):
        def replace(*_, **kw):
            self.project.rename(self.project.with_name("original"))
            self.project.mkdir()
            self.file.write_bytes(b'{}')
            return dict(status="pass", items=[{"suppressed": True}])
        with access.approved() as scope:
            with patch.object(cv, "run", replace):
                result = cv.authorized_run([self.name], None, *scope)
                self.assertEqual(result["status"], "unsupported")
                self.assertEqual(result["items"], [])
            self.assertEqual(self.status(scope, self.name), "unsupported")
        with self.assertRaises(ValueError), access.approved():
            self.fail()
        self.prepare("--revoke")

    def test_tampering_and_reauthorization(self):
        grant = self.lab / access.GRANT
        with access.approved() as scope:
            content = grant.read_bytes()
            grant.chmod(0o600)
            grant.write_bytes(content[:-1] + b' ')
            grant.chmod(0o400)
            self.assertEqual(self.status(scope, self.file), "unsupported")
            with self.assertRaises(ValueError), access.approved():
                self.fail()
            self.prepare("--project", str(self.project))
            self.assertEqual(self.status(scope, self.file), "unsupported")
        with access.approved() as new:
            self.assertEqual(self.status(new, self.file), "pass")
        (self.project / "link.json").hardlink_to(grant)
        with self.assertRaises(ValueError), access.approved():
            self.fail()

    def test_links_names_limits_and_traversal(self):
        source = self.home / "other.json"
        source.write_bytes(b'{}')
        (self.project / "sym.json").symlink_to(source)
        (self.project / "hard.json").hardlink_to(source)
        (self.project / "directory").symlink_to(self.home)
        for name in [".hidden.json", "password.json", "account.json", "token.json"]:
            (self.project / name).write_bytes(b'{}')
        with (self.project / "large.json").open("wb") as out:
            out.truncate(cv.MAX_BYTES + 1)
        os.mkfifo(self.project / "pipe.json")
        with access.approved() as scope:
            for name in ["pipe.json", "sym.json", "hard.json", "directory/other.json", "large.json",
                         ".hidden.json", "password.json", "account.json", "token.json",
                         "../../other.json", source]:
                self.assertEqual(self.status(scope, name), "unsupported", name)

    @unittest.skipUnless(importlib.util.find_spec("mcp") and importlib.util.find_spec("PIL"),
                         "Requires the prepared environment")
    def test_packaged_mcp_readonly(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        plugin = self.home / ".stepcode/plugins/codeverify-lab"
        blob = pack.archive()
        self.assertEqual(blob, pack.archive())
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            self.assertEqual(z.namelist(), list(pack.MEMBERS))
            self.assertNotIn("stage.py", z.namelist())
            self.assertIn("puzzle_check.py", z.namelist())
            self.assertIn("billing_check.py", z.namelist())
            self.assertEqual(json.loads(z.read("step.plugin.json"))["version"], cv.capabilities()["version"])
            self.assertFalse(any(Path(n).name.lower() == ".ds_store" for n in z.namelist()))
            z.extractall(plugin)

        async def roundtrip():
            params = StdioServerParameters(command="/bin/sh", args=["start.sh"], cwd=str(plugin),
                                           env={"HOME": str(self.home)})
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    tools = (await client.list_tools()).tools
                    self.assertEqual({t.name for t in tools}, {"verify_capabilities", "verify_check"})
                    self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
                    caps = (await client.call_tool("verify_capabilities", {})).structuredContent
                    self.assertEqual(caps["approved_scope"], "project")
                    self.assertEqual(caps["max_files"], 1)
                    self.assertEqual(caps["version"], "0.5.1-rc.4")
                    self.assertIn("time_billing", caps["condition_fields"])
                    self.assertIn("sokoban", caps["condition_fields"])
                    from test_special import cases
                    for data, conditions, expected, method in cases():
                        raw = json.dumps(data).encode()
                        self.file.write_bytes(raw)
                        args = {"paths": [str(self.file)]}
                        if conditions is not None:
                            args["rules"] = conditions
                        result = await client.call_tool("verify_check", args)
                        self.assertFalse(result.isError)
                        output = result.structuredContent
                        self.assertEqual(output["status"], expected, output)
                        detail = output["items"][0]["details"]
                        self.assertEqual(detail["check"], method)
                        self.assertEqual(detail["technical_pass"], expected == "pass")
                        self.assertEqual(self.file.read_bytes(), raw)
                    file = self.project / "photo 1.jpg"
                    outside = self.inbox / file.name
                    cv.write_photo(outside, (72, 48))
                    for width, expected in [(71, "fail"), (72, "review")]:
                        cv.write_photo(file, (width, 48))
                        data = file.read_bytes()
                        for path, status in [(file, expected), (outside, "unsupported")]:
                            result = (await client.call_tool("verify_check", {
                                "paths": [str(path)], "rules": {"width": 72, "height": 48}})).structuredContent
                            self.assertEqual(result["status"], status)
                        self.assertEqual(file.read_bytes(), data)
                    self.prepare("--revoke")
                    for path in [file, outside]:
                        result = await client.call_tool("verify_check", {"paths": [str(path)]})
                        self.assertEqual(result.structuredContent["status"], "unsupported")

        asyncio.run(roundtrip())


if __name__ == "__main__":
    unittest.main()
