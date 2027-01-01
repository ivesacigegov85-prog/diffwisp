from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase

from diffwisp.engine import review
from diffwisp.git import Comparison, Repository


def inspect(before=None, after=None, **kwargs):
    return review(Comparison.memory("sample", before or {}, after or {}), **kwargs)


def introduced(source, path="main.py", **context):
    data = {path: source, **context}
    return inspect(context, data).introduced()


def codes(issues):
    return {f.rule for f in issues}


class Sandbox(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def put(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            file.write_bytes(text)
        else:
            file.write_text(text, encoding="utf-8", newline="\n")
        return file


class GitSandbox(Sandbox):
    def setUp(self):
        super().setUp()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "tests@example.invalid")
        self.git("config", "user.name", "Test")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args):
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in {"GIT_DIR", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_WORK_TREE"}
        }
        return (
            subprocess.run(
                ["git", *args], cwd=self.root, env=env, check=True, capture_output=True, timeout=30
            )
            .stdout.decode("utf-8")
            .strip()
        )

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "fixture")
        return self.git("rev-parse", "HEAD")

    def review(self, **kwargs):
        with Repository(self.root) as repo:
            return review(repo.compare(**kwargs))
