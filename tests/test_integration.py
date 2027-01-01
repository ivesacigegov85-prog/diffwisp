from pathlib import Path

from diffwisp.inventory import Inventory
from diffwisp.model import ReviewError
from tools.action import arguments, publish

from .support import Sandbox, codes, inspect
from .test_cli import invoke


class InventoryChecks(Sandbox):
    def test_python_path_only_no_execution(self):
        marker = self.root / "ran"
        self.put("site/demo.py", f"open({str(marker)!r},'w').close()")
        self.put("site/local/__init__.py", "")
        self.put("site/extra.cpython-312-linux-gnu.so", b"")
        self.put("site/untrusted.pth", f"import pathlib; pathlib.Path({str(marker)!r}).touch()")
        source = "import demo, local, extra, sys, missing\n"
        report = inspect({}, {"app.py": source}, inventory=Inventory.load(site=self.root / "site"))
        self.assertFalse(marker.exists())
        self.assertEqual(codes(report.findings), {"DW109"})
        self.assertIn("missing", report.findings[0].evidence)
        self.assertFalse(report.findings[0].confirmed)
        self.assertNotIn(str(self.root), str(report.to_dict()))

    def test_node_scoped_names_and_optional_resolvers(self):
        self.put("deps/@org/core/package.json", "{}")
        self.put("deps/solid/package.json", "{}")
        src = """import {a,b} from "@org/core";
import "solid";
import fs from "node:fs";
import {a1,a2} from "@org/unknown";
import "@/alias";
"""
        report = inspect({}, {"a.ts": src}, inventory=Inventory.load(modules=self.root / "deps"))
        self.assertEqual(len(report.findings), 1)
        self.assertEqual(report.findings[0].rule, "DW109")
        self.assertIn("@org/unknown", report.findings[0].evidence)

    def test_absence_not_double_charged(self):
        src = {"requirements.txt": "installed", "file.py": "import missing"}
        report = inspect({}, src, inventory=Inventory(python=frozenset()))
        self.assertEqual(codes(report.findings), {"DW109"})

    def test_missing_dir(self):
        with self.assertRaises(ReviewError):
            Inventory.load(site=self.root / "not-found")


class ActionChecks(Sandbox):
    def test_invalid_options(self):
        with self.assertRaises(ValueError):
            arguments({}, self.root)

    def test_github_summary_and_gate_before_output(self):
        env = {
            "GITHUB_WORKSPACE": "directory with spaces",
            "REVIEW_BASE": "main",
            "REVIEW_PR": "7",
            "REVIEW_MIN_SCORE": "90",
            "REVIEW_HEAD": "revision",
            "REVIEW_FAIL_ON": "warning",
            "GITHUB_STEP_SUMMARY": str(self.root / "job.md"),
            "GITHUB_OUTPUT": str(self.root / "outputs"),
        }
        options = arguments(env, self.root)
        self.assertIn("--no-source", options)
        self.assertIn("--merge-base", options)
        self.assertEqual(options[options.index("--pr") + 1], "7")
        self.assertEqual(options[1], "directory with spaces")
        self.assertNotIn("--plugin", options)
        result = invoke("demo", "--out-dir", self.root, "--min-score", "90")
        self.assertEqual(result[0], 1)
        publish(env, self.root)
        self.assertIn("## Diffwisp", Path(env["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf8"))
        outputs = Path(env["GITHUB_OUTPUT"]).read_text(encoding="utf8")
        self.assertIn("introduced=6", outputs)
        self.assertIn(f"report-path={self.root}", outputs)
