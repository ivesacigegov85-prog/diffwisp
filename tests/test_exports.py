import base64
import hashlib
import json
import re
from unittest import TestCase

from diffwisp.demo import demo
from diffwisp.policy import Policy
from diffwisp.render import render

from .support import inspect


class ExportTests(TestCase):
    def setUp(self):
        self.report = demo()

    def test_json_and_html_are_the_same_report(self):
        page = render(self.report, "html")
        data = json.loads(
            re.search(r'<script id="payload" type="application/json">(.+?)</script>', page, re.S)[1]
        )
        self.assertEqual(data["report"], json.loads(render(self.report, "json")))
        self.assertEqual(data["summary"], render(self.report, "github"))
        self.assertEqual(data["sarif"], json.loads(render(self.report, "sarif")))
        script = re.search(r"<script>(.+?)</script>", page, re.S)[1]
        encoded = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn("sha256-" + encoded, page)
        self.assertIn("connect-src 'none'", page)
        self.assertNotIn("<script src=", page)
        self.assertNotIn("@@DATA@@", page)
        self.assertNotIn("@@HASH@@", page)

    def test_prompt_has_only_new_confirmed_items(self):
        payload = render(self.report, "prompt")
        confirmed = self.report.introduced(confirmed_only=True)
        for f in confirmed:
            self.assertIn(f"{f.path}:{f.line}", payload)
            for part in (f.title, f.evidence, f.fix, f.acceptance):
                self.assertIn(part, payload)
        self.assertEqual(payload.count("### "), len(confirmed))
        self.assertNotIn("reserve_stock", payload)
        self.assertNotIn("src/storage.py", payload)

    def test_prompt_empty_on_uncertainty(self):
        report = inspect({}, {"main.py": "def save(): return True"})
        self.assertIn("No newly confirmed", render(report, "prompt"))

    def test_sarif_does_not_invent_post_change_lines_for_deletions(self):
        sarif = json.loads(render(self.report, "sarif"))
        self.assertEqual(sarif["version"], "2.1.0")
        run = sarif["runs"][0]
        self.assertEqual(
            {x["id"] for x in run["tool"]["driver"]["rules"]},
            {f.rule for f in self.report.introduced()},
        )
        for item in run["results"]:
            if item["ruleId"] == "DW401":
                self.assertNotIn("locations", item)
                self.assertEqual(
                    item["properties"]["previousLocation"],
                    {"path": "tests/test_checkout.py", "line": 5},
                )
            if item["ruleId"] == "DW302":
                self.assertEqual(
                    item["locations"][0]["physicalLocation"]["region"]["startLine"], 14
                )

    def test_sarif_paths_are_uris_and_fingerprints_do_not_collide(self):
        result = inspect({}, {"space #1/你好.py": "# TODO\n# TODO\n"})
        items = json.loads(render(result, "sarif"))["runs"][0]["results"]
        self.assertNotEqual(items[0]["partialFingerprints"], items[1]["partialFingerprints"])
        uri = items[0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        self.assertEqual(uri, "space%20%231/%E4%BD%A0%E5%A5%BD.py")

    def test_hostile_source_and_filename_not_interpreted_as_markup(self):
        attack = "</script><script>alert('unsafe')</script>"
        report = inspect({}, {"<img src=x onerror=alert(1)>.py": f"x = {attack!r}\n# TODO\n"})
        page = render(report, "html")
        self.assertEqual(page.count("</script>"), 2)
        self.assertNotIn("<img src=x", page)
        self.assertNotIn(attack, page)
        self.assertNotIn("<img src=x", render(report, "github"))
        self.assertIn("&lt;img", render(report, "markdown"))

    def test_source_free_exports(self):
        report = inspect(
            {}, {"a.py": "# TODO\nx='DO_NOT_REPRODUCE'\n"}, policy=Policy(include_source=False)
        )
        for fmt in ("text", "html", "github", "sarif", "markdown", "json", "prompt"):
            with self.subTest(fmt=fmt):
                self.assertNotIn("DO_NOT_REPRODUCE", render(report, fmt))

    def test_markdown_and_summary(self):
        summary = render(self.report, "github")
        self.assertIn("## Diffwisp", summary)
        self.assertIn("DW302", summary)
        self.assertNotIn("Deductions · before", summary)
        self.assertIn("Deductions · before", render(self.report, "markdown"))
        huge = inspect({}, {"x.py": "\n".join("# TODO " + str(i) for i in range(300))})
        self.assertIn("288 more", render(huge, "github"))
        self.assertLess(len(render(huge, "github").encode()), 60000)

    def test_reproducible(self):
        self.assertEqual(render(self.report, "json"), render(demo(), "json"))
