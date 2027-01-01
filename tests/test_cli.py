import io
import json
import threading
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

from diffwisp.cli import OUTPUTS, main
from diffwisp.demo import demo
from diffwisp.history import recent
from diffwisp.model import ReviewError, Rule
from diffwisp.plugins import Registry
from diffwisp.render import render
from diffwisp.server import make_server

from .support import GitSandbox, Sandbox, codes, inspect

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def invoke(*args):
    output, errors = io.StringIO(), io.StringIO()
    with redirect_stdout(output), redirect_stderr(errors):
        status = main([str(a) for a in args])
    return status, output.getvalue(), errors.getvalue()


class CliTests(Sandbox):
    def test_history_is_opt_in_and_sourceless(self):
        db = self.root / "history.sqlite"
        self.assertEqual(invoke("history", db)[0], 2)
        self.assertFalse(db.exists())
        self.assertEqual(invoke("demo", "--save-history", db)[0], 0)
        self.assertEqual(invoke("demo", "--save-history", db)[0], 0)
        rows = recent(db, 1)
        self.assertEqual(rows[0]["id"], 2)
        self.assertEqual(rows[0]["new_findings"], len(demo().introduced()))
        self.assertNotIn(b"src/checkout.py", db.read_bytes())
        self.assertNotIn(b"reserve_stock", db.read_bytes())
        self.assertEqual(len(json.loads(invoke("history", db, "--json")[1])), 2)
        self.assertEqual(invoke("history", db, "--limit", "0")[0], 2)

    def test_all_formats_written_before_blocking(self):
        dest = self.root / "my report"
        status, out, err = invoke(
            "demo", "--out-dir", dest, "--fail-on", "confirmed", "--lang", "zh"
        )
        self.assertEqual(status, 1)
        self.assertEqual(out, "")
        self.assertIn("Reports:", err)
        self.assertEqual(set(OUTPUTS.values()), {f.name for f in dest.iterdir()})
        self.assertIn('<html lang="zh">', (dest / "report.html").read_text(encoding="utf-8"))
        self.assertEqual(json.loads((dest / "report.sarif").read_bytes())["version"], "2.1.0")

    def test_usage_errors_and_gates(self):
        for args in (
            ("demo", "--min-score", "101"),
            ("demo", "--format", "unsupported"),
            ("demo", "--config", self.root / "missing.toml"),
            ("scan", self.root),
        ):
            with self.subTest(args=args):
                self.assertEqual(invoke(*args)[0], 2)
        self.assertEqual(invoke("demo", "--min-score", "0")[0], 0)
        self.assertEqual(invoke("demo", "--min-score", "99")[0], 1)
        self.assertEqual(invoke("demo", "--fail-on", "error")[0], 1)
        self.assertEqual(invoke("demo", "--config", EXAMPLES / "policy.toml")[0], 0)
        self.assertIn("DW101", invoke("rules")[1])

    def test_plugin_registration_and_export(self):
        registry = Registry().load([EXAMPLES / "plugin.py"])
        result = inspect({}, {"a.py": "print(1)\n", "b.note": "TBD"}, registry=registry)
        self.assertEqual(codes(result.introduced()), {"TEAM101", "NOTE101"})
        self.assertIn("b.note:1 [NOTE101]", render(result, "locations", registry))
        self.assertEqual(
            invoke("demo", "--plugin", EXAMPLES / "plugin.py", "-f", "locations")[0], 0
        )
        self.assertIn("TEAM101", invoke("rules", "--plugin", EXAMPLES / "plugin.py")[1])

    def test_plugin_errors_are_explicit(self):
        with self.assertRaises(ReviewError):
            Registry().load([self.put("bad.py", "def register(api): raise ValueError('wrong')")])
        registry = Registry()
        with self.assertRaises(ValueError):
            registry.reporter("json", lambda report: "")
        with self.assertRaises(ValueError):
            registry.language(".py", lambda src: None)
        rule = Rule("TEST123", "test", "tests", "warning", 1, "fix", "accept")
        registry.rule(rule, lambda src: ["bad"])
        with self.assertRaises(ReviewError):
            inspect({}, {"a.py": "x = 1"}, registry=registry)

    def test_server_has_one_opaque_read_only_route(self):
        calls = []

        def scan():
            calls.append(True)
            return demo()

        server, url = make_server(scan)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            u = urlsplit(url)

            def get(path, method="GET", headers=None):
                http = HTTPConnection(u.hostname, u.port, timeout=5)
                try:
                    http.request(method, path, headers=headers or {})
                    response = http.getresponse()
                    return response.status, response.read()
                finally:
                    http.close()

            self.assertEqual(get("/")[0], 404)
            self.assertEqual(get(u.path, headers={"Host": "wrong.invalid"})[0], 403)
            self.assertEqual(get(u.path, method="POST")[0], 501)
            status, data = get(u.path)
            self.assertEqual(status, 200)
            self.assertIn(b'"live":"rescan"', data)
            offline = get(u.path + "report.html")[1]
            self.assertIn(b'"live":""', offline)
            self.assertNotIn(u.path.encode(), offline)
            self.assertEqual(len(calls), 2)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(3)


class GitCliTests(GitSandbox):
    def test_default_and_exit_codes(self):
        self.put("a.py", "# TODO same\n")
        self.commit()
        self.put("a.py", "\n# TODO same\n")
        status, out, _ = invoke(self.root, "-f", "json", "--fail-on", "confirmed")
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(out)["findings"][0]["status"], "existing")
        self.put("a.py", "def save(): return True\n")
        self.assertEqual(invoke(self.root, "--fail-on", "confirmed")[0], 0)
        self.assertEqual(invoke(self.root, "--fail-on", "error")[0], 1)

    def test_no_measurement_requires_explicit_gate(self):
        self.put("demo.txt", "hello")
        self.assertEqual(invoke(self.root)[0], 0)
        self.assertEqual(invoke(self.root, "--require-complete")[0], 1)
        self.assertEqual(invoke(self.root, "--min-score", "10")[0], 1)
