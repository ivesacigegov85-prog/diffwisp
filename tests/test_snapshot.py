"""Regression cases for separating existing human edits from a later round."""

import json

from diffwisp import snapshot
from diffwisp.engine import review
from diffwisp.git import Repository
from diffwisp.model import ReviewError
from diffwisp.policy import Policy

from .support import GitSandbox, codes
from .test_cli import invoke


class SnapshotTests(GitSandbox):
    def baseline(self, **kwargs):
        with Repository(self.root) as repo:
            return snapshot.save(repo, "before", kwargs.pop("policy", Policy()), **kwargs)

    def changes(self):
        with Repository(self.root) as repo:
            comparison, coverage = snapshot.compare(repo, "before", Policy())
            return review(comparison, coverage_before=coverage)

    def test_ignore_existing_staged_unstaged_and_untracked_edits(self):
        self.put("x.py", "x = 1\n")
        self.put("progress.py", "x=1\n")
        self.commit()
        self.put("x.py", "x = 2\n")
        self.git("add", "x.py")
        self.put("x.py", "x = 3\n")
        self.put("progress.py", "# TODO existing\n")
        self.put("notes.py", "# TODO another\n")
        state = self.git("status", "--porcelain")
        staged = self.git("diff", "--cached")
        self.baseline()
        self.assertFalse(self.changes().changes)
        self.assertEqual(state, self.git("status", "--porcelain"))
        self.assertEqual(staged, self.git("diff", "--cached"))
        self.put("x.py", "x = 3\ndef save(): pass\n")
        result = self.changes()
        self.assertEqual([c.path for c in result.changes], ["x.py"])
        self.assertEqual((result.changes[0].additions, result.changes[0].deletions), (1, 0))
        self.assertEqual(codes(result.findings), {"DW203"})

    def test_changes_within_same_file_pair_existing_observations(self):
        self.put("a.py", "pass\n")
        self.commit()
        self.put("a.py", "# TODO manual\n")
        self.baseline()
        self.put("a.py", "\n# TODO manual\ndef execute(): return True\n")
        report = self.changes()
        self.assertEqual(
            [(x.rule, x.status) for x in report.findings], [("DW105", "new"), ("DW204", "existing")]
        )

    def test_initial_repo_and_new_commit_since_capture(self):
        self.put("mine.py", "# TODO manual\n")
        saved = self.baseline()
        self.assertEqual(saved["base"], "")
        self.commit()
        self.put("other.py", "def placeholder(): pass\n")
        self.commit()
        self.assertEqual([c.path for c in self.changes().changes], ["other.py"])

    def test_only_dirty_source_and_no_sensitive_contents(self):
        self.put("unchanged.py", "leave_this_in_git = True\n")
        self.commit()
        self.put(".env", "PASSWORD=sensitive-env-value\n")
        self.put("bin.dat", b"unreadable-value\x00")
        self.put("skip.py", "excluded_value = 1")
        self.put("visible.py", "def placeholder(): pass\n")
        result = self.baseline(policy=Policy(exclude=("skip.py",)))
        self.assertEqual(result["skipped"], [".env", "bin.dat", "skip.py"])
        payload = json.dumps(result)
        for secret in (
            "sensitive-env-value",
            "unreadable-value",
            "excluded_value",
            "leave_this_in_git",
        ):
            self.assertNotIn(secret, payload)
        self.assertEqual(list(result["overlay"]), ["visible.py"])
        report = self.changes()
        self.assertEqual(len(report.changes), 3)
        self.assertTrue(all(c.skipped for c in report.changes))
        self.assertFalse(report.findings)

    def test_untracked_removal_and_restored_deletion(self):
        tracked = self.put("old.py", "x=1\n")
        self.commit()
        tracked.unlink()
        fresh = self.put("new.py", "def useful(): return 42\n")
        self.baseline()
        self.put("old.py", "x=1\n")
        fresh.unlink()
        report = self.changes()
        self.assertEqual(
            [(c.path, c.kind) for c in report.changes], [("new.py", "deleted"), ("old.py", "added")]
        )
        self.assertEqual(codes(report.findings), {"DW106"})

    def test_git_rename_after_capture(self):
        self.put("old.py", "def empty(): pass\n")
        self.commit()
        self.baseline()
        self.git("mv", "old.py", "new.py")
        report = self.changes()
        self.assertEqual(report.changes[0].kind, "renamed")
        self.assertFalse(report.introduced())

    def test_reject_overwrite_and_invalid_name_or_schema(self):
        self.put("a.py", "x=1\n")
        self.baseline()
        with self.assertRaises(ReviewError):
            self.baseline()
        self.put("a.py", "x=2\n")
        self.baseline(replace=True)
        self.assertFalse(self.changes().changes)
        with Repository(self.root) as repo:
            for name in ("../bad", "name/name", "a.json", ""):
                with self.assertRaises(ReviewError):
                    snapshot.compare(repo, name, Policy())
            path = self.root / ".git/diffwisp/snapshot-before.json"
            path.write_text('{"format":"invalid"}', encoding="utf-8")
            with self.assertRaises(ReviewError):
                snapshot.forget(repo, "before")
            self.assertTrue(path.exists())

    def test_invalid_base_never_passed_as_a_git_option(self):
        self.put("a.py", "x=1\n")
        saved = self.baseline()
        path = self.root / ".git/diffwisp/snapshot-before.json"
        saved["base"] = "--help"
        path.write_text(json.dumps(saved), encoding="utf-8")
        with self.assertRaisesRegex(ReviewError, "Invalid snapshot"):
            self.changes()

    def test_cli_snapshot_and_coverage(self):
        coverage = self.put("coverage.info", "SF:x\nDA:1,1\nDA:2,0\n")
        self.put(".gitignore", "coverage.info\n")
        self.put("start.py", "x=1\n")
        self.commit()
        status, out, _ = invoke("snapshot", self.root, "--name", "edit", "--coverage", coverage)
        self.assertEqual(status, 0)
        self.assertIn("Saved edit", out)
        self.assertEqual(invoke("snapshot", self.root, "--list")[1], "edit\n")
        self.put("start.py", "x=2\n")
        coverage.write_text("SF:x\nDA:1,0\nDA:2,0\n", encoding="utf-8")
        status, out, _ = invoke(
            "scan", self.root, "--since", "edit", "--coverage-after", coverage, "-f", "json"
        )
        self.assertEqual(status, 0)
        result = json.loads(out)
        self.assertEqual(result["metrics"]["coverage"], {"before": 50, "after": 0, "delta": -50})
        self.assertEqual([v["rule"] for v in result["findings"]], ["DW404"])
        self.assertEqual(invoke(self.root, "--since", "edit", "--staged")[0], 2)
        self.assertEqual(invoke("snapshot", self.root, "--name", "edit", "--delete")[0], 0)
        self.assertEqual(invoke(self.root, "--since", "edit")[0], 2)
