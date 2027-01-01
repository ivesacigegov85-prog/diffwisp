from unittest import TestCase

from diffwisp.diff import make_diff
from diffwisp.model import Change
from diffwisp.policy import Policy

from .support import inspect


class DiffTests(TestCase):
    def test_multihunk_new_line_uses_new_coordinates(self):
        lines = [f"line {i}\n" for i in range(30)]
        other = ["first\n", "second\n", *lines[:23], "new\n", *lines[23:]]
        change = Change("file", "file", "modified")
        make_diff(change, "".join(lines), "".join(other), Policy(), 100)
        self.assertEqual(len(change.hunks), 2)
        line = next(n for n in change.hunks[-1]["lines"] if n["kind"] == "add")
        self.assertEqual(line, {"kind": "add", "old": None, "new": 26, "text": "new"})
        self.assertEqual((change.additions, change.deletions), (3, 0))

    def test_both_sides_and_end_of_file(self):
        result = inspect({"f.py": "a=1\nb=2\n"}, {"f.py": "a=1\nb=3"})
        change = result.changes[0]
        self.assertEqual((change.additions, change.deletions), (1, 1))
        self.assertEqual(
            [x["kind"] for x in change.hunks[0]["lines"]], ["context", "delete", "add"]
        )

    def test_multilingual_filenames_and_line_separator_in_string(self):
        text = "x='a\u2028b'\n# TODO\n"
        change = inspect({}, {"路径/ñ.py": text}).changes[0]
        self.assertEqual(change.additions, 2)
        self.assertEqual(change.hunks[0]["lines"][1]["text"], "# TODO")

    def test_no_source_retains_accounting(self):
        result = inspect({}, {"a.py": "# TODO\n"}, policy=Policy(include_source=False))
        change = result.changes[0]
        self.assertEqual(change.hunks, [])
        self.assertEqual(change.additions, 1)
        self.assertFalse(change.diff_available)
        self.assertEqual(result.findings[0].line, 1)

    def test_oversized_or_binary_handling(self):
        result = inspect(
            {},
            {
                "a.py": "a" * 300,
                "bin": b"\xff",
                "data.txt": b"x\x00b",
                "lfs": "version https://git-lfs.github.com/spec/v1\n",
            },
            policy=Policy(max_bytes=200),
        )
        self.assertEqual(len({c.skipped for c in result.changes}), 4)
        self.assertFalse(result.findings)
        self.assertTrue(result.warnings)

    def test_exclusions_do_not_consume_analysis_slots(self):
        result = inspect(
            {},
            {".env": "secret", "vendor/demo.py": "", "x.py": "# TODO\n"},
            policy=Policy(max_files=1),
        )
        self.assertEqual([f.rule for f in result.findings], ["DW204"])
        self.assertFalse(result.changes[0].counts_available)
        self.assertTrue(result.changes[-1].counts_available)

    def test_unavailable_line_counts_are_explicit(self):
        change = Change("notes", "notes", "modified")
        make_diff(change, "a\n" * 11000, "b\n" * 11000, Policy(), 1)
        self.assertFalse(change.counts_available)
        self.assertTrue(change.truncated)

    def test_truncated_preview_does_not_truncate_scan(self):
        result = inspect({}, {"a.py": "a=1\nb=2\n# TODO last\n"}, policy=Policy(max_diff_lines=1))
        change = result.changes[0]
        self.assertTrue(change.truncated)
        self.assertEqual((len(change.hunks[0]["lines"]), change.additions), (1, 3))
        self.assertEqual(result.findings[0].line, 3)

    def test_excluded_files_and_no_hunk_secret(self):
        secret = "dummy-not-for-reports"
        result = inspect(
            {},
            {
                "a.py": f'PASSWORD = "{secret}"\n',
                ".env": f"A={secret}",
                "k.pem": secret,
                "b.txt": f"-----BEGIN PRIVATE KEY-----\n{secret}\n-----END PRIVATE KEY-----\n",
            },
        )
        self.assertNotIn(secret, str(result.to_dict()))
        self.assertIn("[redacted]", str(result.to_dict()))
        self.assertEqual(sum(c.skipped == "sensitive file" for c in result.changes), 2)

    def test_setting_prefixes_do_not_disclose_values(self):
        for name in ("DB_PASSWORD", "GITHUB_TOKEN", "authToken", "AWS_SECRET_ACCESS_KEY"):
            result = inspect({}, {"a.py": f'{name} = "HIDDEN-VALUE"'})
            self.assertNotIn("HIDDEN-VALUE", str(result.to_dict()))
