from diffwisp.engine import review
from diffwisp.git import Entry, Repository, Tree, _windows_git
from diffwisp.model import ReviewError, Unavailable

from .support import GitSandbox, Sandbox, codes


class WindowsDiscoveryTests(Sandbox):
    def test_explicit_path_precedes_bundled_git(self):
        found = self.put("Git tools/cmd/git.exe", b"")
        fallback = self.put("bundle/git.exe", b"")
        self.assertEqual(_windows_git([f'"{found.parent}"'], [fallback.parent]), str(found))
        self.assertEqual(_windows_git([], [fallback.parent]), str(fallback))

    def test_no_implicit_current_directory_or_cmd_wrappers(self):
        self.put("wrappers/git.cmd", "")
        with self.assertRaisesRegex(ReviewError, "Git 2.36"):
            _windows_git(["", ".", "relative", str(self.root / "wrappers")], [])


class RepositoryTests(GitSandbox):
    def test_unborn_head_and_initial_commit(self):
        self.put("staged.py", "def example(): pass\n")
        self.git("add", "staged.py")
        self.put("fresh.py", "# TODO document\n")
        self.assertEqual(len(self.review().changes), 2)
        staged = self.review(staged=True)
        self.assertEqual([c.path for c in staged.changes], ["staged.py"])
        first = self.commit()
        result = self.review(commit=first)
        self.assertEqual(result.base, "empty tree")
        self.assertEqual(len(result.changes), 2)
        self.assertEqual(codes(result.findings), {"DW203", "DW204"})
        self.assertEqual(self.review().changes, [])

    def test_staged_unstaged_untracked_and_ignore(self):
        path = "src/应用 module.py"
        self.put(".gitignore", "ignore.py\n")
        self.put(path, "x = 1\n")
        self.commit()
        self.put(path, "def saved(): pass\n")
        self.git("add", path)
        self.put(path, "def saved(): return 1\n")
        self.put("ignore.py", "def ignored(): pass\n")
        self.put("extra.py", "# TODO fix\n")
        state = self.git("status", "--porcelain=v1")
        with Repository(self.root / "src") as repo:
            staged = review(repo.compare(staged=True))
            working = review(repo.compare())
            tracked = review(repo.compare(tracked_only=True))
        self.assertEqual(codes(staged.findings), {"DW203"})
        self.assertEqual(codes(working.findings), {"DW204"})
        self.assertEqual([c.path for c in working.changes], ["extra.py", path])
        self.assertEqual([c.path for c in tracked.changes], [path])
        self.assertEqual(self.git("status", "--porcelain=v1"), state)

    def test_deleted_file_and_rename(self):
        original = self.put("test_gone.py", "def test_behavior(): assert ready()\n")
        self.put("old.py", "def unchanged(): pass\n")
        self.commit()
        self.git("mv", "old.py", "new name.py")
        original.unlink()
        result = self.review()
        renamed = next(c for c in result.changes if c.kind == "renamed")
        self.assertEqual((renamed.old_path, renamed.path), ("old.py", "new name.py"))
        self.assertEqual(codes(result.introduced()), {"DW401"})
        self.assertEqual(result.introduced()[0].side, "before")
        existing = next(f for f in result.findings if f.rule == "DW203")
        self.assertEqual(existing.status, "existing")
        self.assertEqual(existing.previous_path, "old.py")

    def test_pr_uses_merge_base_and_never_checks_out(self):
        self.put("shared.py", "x = 0\n")
        root = self.commit()
        self.git("checkout", "-qb", "topic")
        self.put("feature.py", "def changed(): pass\n")
        topic = self.commit()
        self.git("update-ref", "refs/pull/42/head", topic)
        self.git("checkout", "-q", "main")
        self.put("different.py", "y = 3\n")
        self.commit()
        self.put("unrelated.py", "# TODO not part of PR\n")
        branches = self.review(base="main", head="topic")
        self.assertEqual(len(branches.changes), 2)
        pr = self.review(base="main", pr=42)
        self.assertEqual(pr.mode, "PR #42")
        self.assertEqual((pr.base, pr.head), (root, topic))
        self.assertEqual([c.path for c in pr.changes], ["feature.py"])
        self.assertEqual(
            pr.changes, self.review(base="main", head="topic", merge_base=True).changes
        )
        self.assertEqual(pr.changes, self.review(pr=11, base="main", head=topic).changes)
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertTrue((self.root / "unrelated.py").is_file())

    def test_unsafe_invalid_and_conflicting_options(self):
        self.put("a.py", "pass\n")
        self.commit()
        with Repository(self.root) as repo:
            for options in (
                {"base": "--help"},
                {"commit": "missing"},
                {"head": "HEAD"},
                {"staged": True, "commit": "HEAD"},
                {"pr": 0},
                {"pr": 100, "base": "main"},
                {"fetch_pr": True},
                {"base": "main", "tracked_only": True},
                {"commit": "HEAD\n--"},
            ):
                with self.subTest(options=options), self.assertRaises(ReviewError):
                    repo.compare(**options)

    def test_no_diagnostics_for_empty_comparison(self):
        self.put("same.py", "def a(): pass\n")
        self.commit()
        result = self.review()
        self.assertEqual(result.findings, [])
        self.assertIsNone(result.scores["after"]["total"])

    def test_repository_scripts_are_not_imported(self):
        self.put(
            "setup.py", f"from pathlib import Path\nPath({str(self.root / 'executed')!r}).touch()\n"
        )
        self.put("diffwisp.toml", 'disabled=["DW204"]\n')
        self.put("other.py", "# TODO verify policy\n")
        self.assertIn("DW204", codes(self.review().findings))
        self.assertFalse((self.root / "executed").exists())

    def test_worktree_symlink_not_followed(self):
        path = self.put("target.py", "x = 3\n")
        self.commit()
        try:
            (self.root / "link.py").symlink_to(path)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        self.assertIn("symbolic link", self.review().changes[0].skipped)

    def test_previous_reports_and_dependencies_are_not_untracked_candidates(self):
        self.put("src/app.py", "def example(): pass\n")
        for folder in ("node_modules", ".diffwisp", "diffwisp-reports", ".venv", "src/vendor"):
            self.put(folder + "/auto.py", "# TODO generated\n")
        result = self.review()
        self.assertEqual([c.path for c in result.changes], ["src/app.py"])

    def test_pr_can_explicitly_fetch_a_local_pull_ref(self):
        self.put("old.py", "def main(): return 1\n")
        first = self.commit()
        self.put("new.py", "# TODO\n")
        head = self.commit()
        self.git("update-ref", "refs/pull/37/head", head)
        self.git("remote", "add", "origin", self.root.as_uri())
        result = self.review(base=first, pr=37, fetch_pr=True)
        self.assertEqual(self.git("rev-parse", "refs/remotes/origin/pr/37"), head)
        self.assertEqual(result.head, head)
        self.assertEqual(codes(result.introduced()), {"DW204"})
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_shallow_parent_is_not_treated_as_initial_commit(self):
        self.put("a.py", "a = 1\n")
        self.commit()
        self.put("a.py", "a = 2\n")
        self.commit()
        self.git("clone", "-q", "--depth=1", self.root.as_uri(), "shallow")
        with (
            Repository(self.root / "shallow") as repo,
            self.assertRaisesRegex(ReviewError, "full history"),
        ):
            repo.compare(commit="HEAD")

    def test_batch_survives_oversize_blob(self):
        self.put("a.py", "a" * 100)
        self.put("b.py", "b")
        commit = self.commit()
        with Repository(self.root) as repo:
            tree = repo.tree(commit)
            with self.assertRaises(Unavailable):
                tree.read("a.py", 5)
            self.assertEqual(tree.read("b.py", 5), "b")

    def test_staged_removal_then_recreated(self):
        self.put("a.py", "old = 1\n")
        self.commit()
        self.git("rm", "-q", "a.py")
        self.put("a.py", "new = 2\n")
        working = self.review()
        self.assertEqual(len(working.changes), 1)
        self.assertEqual(working.changes[0].kind, "modified")
        self.assertEqual(self.review(staged=True).changes[0].kind, "deleted")


class OutsideGit(Sandbox):
    def test_repository_required(self):
        with self.assertRaises(ReviewError):
            Repository(self.root)
        with self.assertRaises(ReviewError):
            Repository(self.root / "none")

    def test_special_entries_skipped(self):
        for mode in ("120000", "160000", "unmerged"):
            with self.subTest(mode=mode), self.assertRaises(Unavailable):
                Tree("head", {"a": Entry(mode)}).read("a", 1024)
