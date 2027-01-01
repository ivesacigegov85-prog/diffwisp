from unittest import TestCase

from .support import codes, inspect, introduced


class Manifests(TestCase):
    def test_dependency_counts_from_python_and_js(self):
        before = {
            "pyproject.toml": '[project]\ndependencies=["requests>=2", "sqlalchemy"]\n',
            "requirements.txt": "requests==2.3\n",
            "package.json": '{"dependencies":{"react":"1"}}',
        }
        after = before | {
            "requirements.txt": "requests==2.3\nPillow[alpha]==1.1\n",
            "package.json": '{"dependencies":{"preact":"2"},"devDependencies":{"typescript":"5"}}',
        }
        metric = inspect(before, after).metrics["dependencies"]
        self.assertEqual((metric["before"], metric["after"], metric["delta"]), (3, 5, 2))
        self.assertEqual(metric["added"], ["js:preact", "js:typescript", "py:pillow"])
        self.assertEqual(metric["removed"], ["js:react"])

    def test_invalid_or_conflicting_config(self):
        examples = [
            ("package.json", '{"x":1,"x":2}', "DW305"),
            ("a.json", '{"x"}', "DW306"),
            ("settings.toml", "abc=3\nabc=4", "DW305"),
            ("pyproject.toml", "[a\n", "DW306"),
            ("requirements.txt", "ab==1\nab==2", "DW305"),
            (".env.example", "A=1\nA=3", "DW305"),
            ("ci.yml", "<<<<<<< HEAD\nkey: 1\n=======\nkey: 2\n>>>>>>> collab\n", "DW305"),
        ]
        for path, body, code in examples:
            with self.subTest(path=path):
                self.assertEqual(codes(introduced(body, path)), {code})

    def test_duplicate_key_with_colon_on_next_line(self):
        result = introduced('{\n"a": 1,\n"a"\n: 2}', "data.json")
        self.assertEqual([(f.rule, f.line) for f in result], [("DW305", 3)])

    def test_json_nonfinite_numbers_report_the_correct_line(self):
        result = introduced('{"NaN": "NaN",\n"score": NaN}', "stats.json")
        self.assertEqual([(f.rule, f.line) for f in result], [("DW306", 2)])

    def test_different_json_objects_and_conditional_pins(self):
        self.assertFalse(introduced('{"a":{"name":0},"b":{"name":1}}', "matrix.json"))
        self.assertFalse(
            introduced(
                'a==1; sys_platform == "win32"\na==2; sys_platform != "win32"', "requirements.txt"
            )
        )

    def test_lock_inconsistency_can_be_attributed_to_unchanged_manifest(self):
        base = {
            "package.json": '{"dependencies":{"api":"3"}}',
            "package-lock.json": '{"packages":{"":{"dependencies":{"api":"3"}}}}',
        }
        result = inspect(
            base, base | {"package-lock.json": base["package-lock.json"].replace("3", "4")}
        )
        self.assertEqual(codes(result.introduced()), {"DW305"})
        self.assertTrue(result.introduced()[0].confirmed)

    def test_removing_dependency_finds_impacted_import(self):
        base = {
            "src/app.js": 'import express from "express";',
            "package.json": '{"dependencies":{"express":"1"}}',
        }
        (issue,) = inspect(base, base | {"package.json": "{}"}).introduced()
        self.assertEqual((issue.rule, issue.path, issue.line), ("DW103", "src/app.js", 1))

    def test_unchanged_context_noise_is_filtered(self):
        base = {"bad.py": "from .import_missing import value\n# TODO\n", "other.py": "x=1\n"}
        result = inspect(base, base | {"other.py": "x=2\n"})
        self.assertFalse(result.findings)

    def test_poetry_and_optional_groups(self):
        manifest = """[tool.poetry.dependencies]
python = "^3.10"
requests = "2"
[tool.poetry.group.dev.dependencies]
pytest = "8"
[project.optional-dependencies]
lint = ["ruff>=0.4"]
"""
        report = inspect(
            {}, {"pyproject.toml": manifest, "main.py": "import requests, pytest, ruff\n"}
        )
        self.assertEqual(report.metrics["dependencies"]["after"], 3)
        self.assertNotIn("DW103", codes(report.findings))

    def test_json_duplicate_evidence_points_to_second_occurrence(self):
        src = '{\n "key":0,\n "other":{\n "key":1,\n "key":2\n }\n}'
        (issue,) = introduced(src, "data.json")
        self.assertEqual(issue.line, 5)
        self.assertIn("line 4", issue.evidence)

    def test_plain_yaml_keys_respect_scopes(self):
        source = "a:\n  mode: draft\nb:\n  mode: preview\n  mode: prod\n"
        (item,) = introduced(source, "config.yaml")
        self.assertEqual((item.rule, item.line, item.confirmed), ("DW305", 5, False))
        self.assertFalse(introduced("a:\n  - key: v\n  - key: x\n", "config.yml"))

    def test_simple_yaml_avoids_multiline_false_positive(self):
        src = "message: |\n  title: red\n  title: blue\n"
        self.assertFalse(introduced(src, "notes.yaml"))

    def test_same_missing_module_multiple_symbols_not_charged_twice(self):
        for path, source in (
            ("src/index.ts", 'import {a,b} from "./missing";'),
            ("app.py", "from .missing import a, b\n"),
        ):
            with self.subTest(path=path):
                self.assertEqual(sum(i.rule == "DW102" for i in introduced(source, path)), 1)

    def test_last_route_removed(self):
        before = {"README.md": "GET /cart", "router.ts": 'router.get("/cart", list);'}
        report = inspect(before, before | {"router.ts": "export const ready = 1;"})
        self.assertTrue(
            any(f.rule == "DW601" and f.path == "README.md" for f in report.introduced())
        )
