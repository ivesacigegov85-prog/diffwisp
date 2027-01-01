from diffwisp.model import WEIGHTS, ReviewError
from diffwisp.policy import Policy, load_policy
from diffwisp.rules import builtin_rules

from .support import Sandbox, codes, inspect


class ScoringTests(Sandbox):
    def test_default_weights_and_unevaluated(self):
        self.assertEqual(list(WEIGHTS.values()), [30, 20, 20, 15, 10, 5])
        result = inspect({"a.py": "x=1\n"}, {"a.py": "x=2\n"})
        for side in ("before", "after"):
            score = result.scores[side]
            self.assertEqual(score["assessed_weight"], 80)
            self.assertEqual(score["earned"], 80)
            self.assertEqual(score["total"], 100)
            for key in ("tests", "documentation"):
                self.assertEqual(score["categories"][key]["status"], "unassessed")
                self.assertIsNone(score["categories"][key]["earned"])
        self.assertEqual(result.scores["delta"], 0)

    def test_no_measurement_is_not_a_perfect_score(self):
        for after in ({}, {"a.md": "hello"}, {"a.dat": b"\x00abc"}):
            with self.subTest(after=after):
                score = inspect({}, after).scores["after"]
                self.assertEqual(score["assessed_weight"], 0)
                self.assertIsNone(score["total"])

    def test_adjusted_cost_can_be_reconstructed(self):
        result = inspect({"a.py": "x=1"}, {"a.py": "def save(): return True"})
        (item,) = result.findings
        self.assertEqual(item.deduction, 10.32)
        self.assertEqual(result.scores["after"]["total"], 87.1)
        self.assertEqual(result.scores["delta"], -12.9)
        d = result.scores["after"]["categories"]["correctness"]["deductions"][0]
        self.assertEqual((d["reason"], d["cost"], d["confidence"]), (item.evidence, 12, 0.86))

    def test_capped_not_negative(self):
        result = inspect({}, {"a.py": "\n".join(f"def item_{i}(): pass" for i in range(10))})
        self.assertEqual(sum(f.deduction for f in result.findings), 20)
        self.assertEqual(result.scores["after"]["categories"]["maintainability"]["earned"], 0)
        self.assertEqual(result.scores["after"]["total"], 75)

    def test_invalidated_file_does_not_resolve_earlier_issue(self):
        result = inspect({"x.py": "def old(): pass"}, {"x.py": "def old(:"})
        self.assertEqual(
            {(f.rule, f.status) for f in result.findings},
            {("DW101", "new"), ("DW203", "unverified")},
        )
        self.assertIsNone(result.scores["delta"])
        self.assertFalse(result.scores["comparable"])

    def test_multiset_matching_and_line_shift(self):
        prior = "# TODO review\n# TODO review\nx=1\n"
        current = "\n\n# TODO review\nx=3\n"
        report = inspect({"a.py": prior}, {"a.py": current})
        self.assertEqual([f.status for f in report.findings], ["existing", "resolved"])
        existing = report.findings[0]
        self.assertEqual((existing.previous_line, existing.line), (1, 3))
        self.assertEqual(report.scores["delta"], 1.25)

    def test_an_empty_handler_moved_between_functions_is_a_new_observation(self):
        for path, pattern in (
            ("mod.py", "def {}():\n    try: run()\n    except OSError: pass\n"),
            ("mod.ts", "function {}() {{ try {{ run() }} catch {{}} }}"),
        ):
            with self.subTest(path=path):
                report = inspect({path: pattern.format("first")}, {path: pattern.format("second")})
                self.assertEqual(
                    [f.status for f in report.findings if f.rule == "DW302"], ["new", "resolved"]
                )

    def test_regression_after_implementation_loss(self):
        old = "def save(data): return send(data)\ndef public(): return x\n"
        new = "def save(data): return True\n"
        report = inspect({"api.py": old}, {"api.py": new})
        self.assertTrue({"DW105", "DW106", "DW307"} <= codes(report.introduced()))
        removed = next(f for f in report.findings if f.rule == "DW106")
        self.assertEqual((removed.side, removed.line, removed.status), ("before", 2, "new"))
        self.assertFalse(removed.confirmed)

    def test_missing_coverage_is_not_zero(self):
        result = inspect({"a.py": "x=1"}, {"a.py": "x=2"}, coverage_before=78)
        self.assertIsNone(result.metrics["coverage"]["delta"])
        self.assertNotIn("DW404", codes(result.findings))
        self.assertIsNone(result.scores["delta"])

    def test_measured_coverage_decline(self):
        result = inspect(
            {"a.py": "x=1"}, {"a.py": "x=2"}, coverage_before=99.2, coverage_after=97.1
        )
        self.assertEqual(result.metrics["coverage"]["delta"], -2.1)
        self.assertIn("DW404", codes(result.findings))
        self.assertEqual(result.scores["after"]["categories"]["tests"]["earned"], 10.5)

    def test_custom_policy_and_syntax_preserving_churn(self):
        old = "x=1\ny=2\nz=3\n"
        new = "# TODO abc\nx = 1\ny = 2\nz = 3\n"
        config = self.put(
            "review.toml",
            'churn=5\ndisabled=["DW204"]\n[weights]\nperformance=5\nmaintainability=25\n[penalties]\nDW205=10',
        )
        policy = load_policy(config, builtin_rules())
        result = inspect({"src.py": old}, {"src.py": new}, policy=policy)
        self.assertEqual(codes(result.findings), {"DW205"})
        self.assertEqual(result.findings[0].deduction, 8.3)
        self.assertEqual(result.scores["after"]["categories"]["maintainability"]["weight"], 25)

    def test_threshold_and_exclusions(self):
        result = inspect(
            {},
            {
                "ignore/tool.py": "def bad(): pass\n",
                "a.py": "def run(x):\n if x: return 2\n return 1",
            },
            policy=Policy(complexity=1, exclude=("ignore/*",)),
        )
        self.assertEqual(codes(result.findings), {"DW206"})
        self.assertEqual(result.changes[1].skipped, "excluded by policy")

    def test_unknown_or_malformed_settings_fail_closed(self):
        for content in (
            "a=1",
            "[weights]\ntests=100",
            'disabled=["UNKNOWN"]',
            'disabled="DW201"',
            "max_files=true",
            "max_context=-1",
            "[penalties]\nDW101=101",
            "[weights]\nother=0",
            "include_source=1",
            "[bad",
            "[penalties]\nDW209=0",
        ):
            with self.subTest(content=content), self.assertRaises(ReviewError):
                load_policy(self.put("policy.toml", content), builtin_rules())

    def test_skip_policy_no_automatic_points(self):
        path = self.put("config.toml", "[weights]\nperformance=0\ncorrectness=40")
        result = inspect({}, {"a.py": "x=1\n"}, policy=load_policy(path, builtin_rules()))
        self.assertEqual(result.scores["after"]["categories"]["performance"]["status"], "disabled")
        self.assertEqual(result.scores["after"]["assessed_weight"], 80)
