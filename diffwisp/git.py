"""Read Git objects in batches. No checkout, stash, index writes or repository hooks."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .diff import IGNORE_PARTS
from .model import ReviewError, Unavailable

# Default scans never start a remote fetch, even in a partial clone.
GIT_ENV = {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
GIT_FLAGS = [
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "diff.renamelimit=1000",
    "--no-pager",
    "--no-replace-objects",
]


def _windows_git(search: list[str], fallback: list[Path]) -> str:
    """Only search explicit absolute locations, never the implicit working directory."""
    paths = [Path(item.strip('"')) for item in search if item]
    for folder in [*paths, *fallback]:
        if folder.is_absolute() and (candidate := folder / "git.exe").is_file():
            return str(candidate)
    raise ReviewError("Git 2.36+ is required. Install Git for Windows and check PATH.")


def _git_program() -> str:
    if os.name != "nt":
        return "git"
    home = Path.home()
    return _windows_git(
        os.get_exec_path(),
        [
            Path(os.getenv("PROGRAMFILES", "")) / "Git/cmd",
            Path(os.getenv("LOCALAPPDATA", "")) / "Programs/Git/cmd",
            home / ".cache/codex-runtimes/codex-primary-runtime/dependencies/native/git/cmd",
        ],
    )


@dataclass(frozen=True)
class Entry:
    mode: str
    oid: str = ""
    data: bytes | None = None


@dataclass
class Tree:
    label: str
    entries: dict[str, Entry]
    repo: Repository | None = None

    @classmethod
    def memory(cls, label: str, files: dict[str, str | bytes]):
        return cls(
            label,
            {
                k: Entry("100644", data=v.encode() if isinstance(v, str) else v)
                for k, v in files.items()
            },
        )

    def read(self, path: str, limit: int) -> str:
        entry = self.entries[path]
        if entry.mode == "omitted":
            raise Unavailable("contents omitted from the saved snapshot")
        if entry.mode == "160000":
            raise Unavailable("Git submodule")
        if entry.mode == "120000":
            raise Unavailable("symbolic link")
        if entry.mode not in ("100644", "100755", "work"):
            raise Unavailable("unmerged or unsupported Git entry")
        if entry.data is not None:
            body = entry.data
        elif self.repo is None:
            raise Unavailable("missing object store")
        elif entry.oid:
            body = self.repo.blob(entry.oid, limit)
        else:
            body = self.repo.read_worktree(path, limit)
        if len(body) > limit:
            raise Unavailable(f"file exceeds {limit:,} bytes")
        if b"\x00" in body:
            raise Unavailable("binary content")
        if body.startswith(b"version https://git-lfs.github.com/spec/"):
            raise Unavailable("Git LFS pointer")
        try:
            return body.decode("utf-8-sig").replace("\r\n", "\n")
        except UnicodeError as exc:
            raise Unavailable("non-UTF-8 content") from exc


@dataclass(frozen=True)
class Delta:
    kind: str
    path: str
    old_path: str | None


@dataclass
class Comparison:
    name: str
    mode: str
    before: Tree
    after: Tree
    deltas: list[Delta]

    @classmethod
    def memory(cls, name: str, before: dict, after: dict):
        changes = []
        for p in sorted(before.keys() | after.keys()):
            if before.get(p) == after.get(p):
                continue
            kind = "added" if p not in before else "deleted" if p not in after else "modified"
            changes.append(Delta(kind, p, p if p in before else None))
        return cls(
            name, "example", Tree.memory("before", before), Tree.memory("after", after), changes
        )


def _path(raw: bytes) -> str:
    try:
        path = raw.decode("utf-8")
    except UnicodeError as exc:
        raise ReviewError(
            "Git paths must use UTF-8. Rename the non-UTF-8 entry to review it."
        ) from exc
    if not path or PurePosixPath(path).is_absolute() or ".." in path.split("/"):
        raise ReviewError("Unsafe repository-relative path.")
    return path


def _deltas(raw: bytes) -> list[Delta]:
    fields = iter(raw.rstrip(b"\0").split(b"\0"))
    result = []
    for status in fields:
        if not status:
            continue
        letter = chr(status[0])
        path = _path(next(fields))
        old = None if letter == "A" else path
        if letter == "R":
            path = _path(next(fields))
        kind = {"R": "renamed", "A": "added", "D": "deleted", "T": "type", "U": "conflict"}.get(
            letter, "modified"
        )
        result.append(Delta(kind, path, old))
    return result


class Repository:
    def __init__(self, directory: Path):
        self.root = directory.resolve()
        if not self.root.is_dir():
            raise ReviewError(f"Not a directory: {self.root}")
        self.command = [_git_program(), *GIT_FLAGS]
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR"}
        }
        self.env.update(GIT_ENV)
        self.root = Path(self.git("rev-parse", "--show-toplevel").decode().rstrip("\r\n")).resolve()
        self._batch = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        if self._batch:
            proc, self._batch = self._batch, None
            proc.stdin.close()
            proc.stdout.close()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    def git(self, *args: str, optional=False) -> bytes:
        try:
            result = subprocess.run(
                [*self.command, *args],
                cwd=self.root,
                env=self.env,
                capture_output=True,
                timeout=90,
                stdin=subprocess.DEVNULL,
            )
        except FileNotFoundError as exc:
            raise ReviewError("Git is required. Install Git and check PATH.") from exc
        except subprocess.TimeoutExpired as exc:
            raise ReviewError(f"Git {args[0]} timed out.") from exc
        if result.returncode and not optional:
            message = result.stderr.decode(errors="replace").strip()
            raise ReviewError(message or f"Git {args[0]} failed. Is the repository shallow?")
        return result.stdout if result.returncode == 0 else b""

    def resolve(self, ref: str, optional=False) -> str:
        if not ref or ref.startswith("-") or any(ord(c) < 32 for c in ref):
            raise ReviewError("Invalid revision. Use a branch, tag or commit hash.")
        oid = (
            self.git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}", optional=True)
            .decode()
            .strip()
        )
        if not oid and not optional:
            raise ReviewError(f"Unknown commit {ref!r}. Fetch the ref or provide full history.")
        return oid

    def blob(self, oid: str, limit: int) -> bytes:
        if not self._batch:
            self._batch = subprocess.Popen(
                [*self.command, "cat-file", "--batch-command"],
                cwd=self.root,
                env=self.env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        proc = self._batch

        def query(verb):
            proc.stdin.write(f"{verb} {oid}\n".encode("ascii"))
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise Unavailable("blob unavailable locally")
            return int(header[2])

        try:
            length = query("info")
            if length > limit:
                raise Unavailable(f"file exceeds {limit:,} bytes")
            if query("contents") != length:
                raise ReviewError("Git returned inconsistent blob sizes.")
            body = proc.stdout.read(length)
            if len(body) != length or proc.stdout.read(1) != b"\n":
                raise ReviewError("Git object stream ended early.")
            return body
        except (OSError, ValueError) as exc:
            raise ReviewError(
                "Could not read Git objects. Git 2.36+ with cat-file --batch-command required."
            ) from exc

    def read_worktree(self, path: str, limit: int) -> bytes:
        file = self.root
        try:
            for part in path.split("/"):
                if part in ("", ".", "..") or (os.name == "nt" and (":" in part or "\\" in part)):
                    raise Unavailable("unsafe path")
                file = file / part
                if file.is_symlink() or getattr(file, "is_junction", lambda: False)():
                    raise Unavailable("symbolic link or junction")
            if not file.resolve().is_relative_to(self.root) or not file.is_file():
                raise Unavailable("not a regular file in this worktree")
            with file.open("rb") as stream:
                return stream.read(limit + 1)
        except (OSError, RuntimeError) as exc:
            raise Unavailable("file unreadable or changed during scan") from exc

    def tree(self, oid: str) -> Tree:
        entries = {}
        if oid:
            for record in self.git("ls-tree", "-rz", oid).split(b"\0"):
                if record:
                    info, name = record.split(b"\t", 1)
                    mode, _, obj = info.decode("ascii").split()
                    entries[_path(name)] = Entry(mode, obj)
        return Tree(oid or "empty tree", entries, self)

    def index(self) -> Tree:
        entries = {}
        for record in self.git("ls-files", "--stage", "-z").split(b"\0"):
            if record:
                info, name = record.split(b"\t", 1)
                mode, obj, stage = info.decode("ascii").split()
                entries[_path(name)] = Entry(mode if stage == "0" else "unmerged", obj)
        return Tree("index", entries, self)

    def _pr(self, number: int, base: str | None, head: str | None, fetch: bool):
        if number < 1:
            raise ReviewError("Use a positive GitHub pull request number.")
        if not base:
            raise ReviewError("Specify the actual PR target with --base (for example origin/main).")
        if fetch and head:
            raise ReviewError("Choose --fetch-pr or --head, not both.")
        if fetch:
            self.resolve(base)
            self.git(
                "fetch",
                "--no-tags",
                "--no-recurse-submodules",
                "origin",
                f"refs/pull/{number}/head:refs/remotes/origin/pr/{number}",
            )
        if not head:
            options = [
                f"refs/remotes/origin/pr/{number}",
                f"refs/pull/{number}/head",
                f"refs/remotes/pull/{number}/head",
                f"refs/heads/pr/{number}",
            ]
            head = next((x for x in options if self.resolve(x, True)), None)
        if not head:
            raise ReviewError(f"PR #{number} is not local. Use --fetch-pr or supply --head SHA.")
        return base, head

    def _first_parent(self, right):
        # Read the actual parent, including shallow boundaries. A missing parent is
        # different from an initial commit and must not become an all-files review.
        first_parent = next(
            (
                line[7:].decode("ascii")
                for line in self.git("cat-file", "commit", right).split(b"\n\n", 1)[0].splitlines()
                if line.startswith(b"parent ")
            ),
            "",
        )
        return self.resolve(first_parent) if first_parent else ""

    @staticmethod
    def _check_mode(commit, staged, base, head, pr, fetch_pr, merge_base, tracked_only):
        branch = bool(base or head or pr is not None)
        revision_modes = sum((bool(commit), staged, branch))
        if revision_modes > 1:
            raise ReviewError("Choose one of --commit, --staged or a branch/PR comparison.")
        if fetch_pr and pr is None:
            raise ReviewError("--fetch-pr requires --pr NUMBER.")
        if (head or merge_base) and not base:
            raise ReviewError("--head and --merge-base require --base.")
        if tracked_only and revision_modes:
            raise ReviewError("--tracked-only applies to the working tree.")

    def _revisions(self, commit, staged, base, head, pr, fetch_pr, merge_base):
        if commit:
            right = self.resolve(commit)
            return "commit", self._first_parent(right), right
        if pr is not None:
            base, head = self._pr(pr, base, head, fetch_pr)
            merge_base = True
        if not base:
            return "staged" if staged else "working tree", self.resolve("HEAD", True), ""
        mode = f"PR #{pr}" if pr is not None else "merge-base" if merge_base else "branches"
        left, right = self.resolve(base), self.resolve(head or "HEAD")
        if merge_base:
            left = self.git("merge-base", left, right).decode().strip()
        return mode, left, right

    def _changed_paths(self, left, right, staged, after):
        if left:
            args = [
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                "--ignore-submodules=dirty",
                "--name-status",
                "-z",
                "--find-renames=50%",
            ]
            if staged:
                args.append("--cached")
            args.append(left)
            if right:
                args.append(right)
            changes = _deltas(self.git(*args, "--"))
        else:
            entries = after.entries if right or staged else self.index().entries
            changes = [Delta("added", name, None) for name in entries]
        return changes

    def _worktree(self, changes, before, after, tracked_only):
        if not tracked_only:
            # Skip dependency trees and earlier reports before Git enumerates every file.
            excludes = [f"--exclude={part}/" for part in sorted(IGNORE_PARTS)]
            untracked = self.git("ls-files", "--others", "--exclude-standard", *excludes, "-z")
            changes.extend(Delta("added", _path(p), None) for p in untracked.split(b"\0") if p)
        # A staged deletion followed by re-creating the same path is one modification.
        by_path = {}
        for change in changes:
            name = change.path
            if change.kind == "added" and name in before.entries:
                change = Delta("modified", name, name)
            by_path[name] = change
        changes = list(by_path.values())
        for c in changes:
            if c.old_path:
                after.entries.pop(c.old_path, None)
        for c in changes:
            if c.kind != "deleted":
                after.entries[c.path] = Entry("work")
        return changes

    def compare(
        self,
        *,
        commit=None,
        staged=False,
        base=None,
        head=None,
        pr=None,
        fetch_pr=False,
        merge_base=False,
        tracked_only=False,
    ) -> Comparison:
        self._check_mode(commit, staged, base, head, pr, fetch_pr, merge_base, tracked_only)
        mode, left, right = self._revisions(commit, staged, base, head, pr, fetch_pr, merge_base)
        before = self.tree(left)
        if right:
            after = self.tree(right)
        elif staged:
            after = self.index()
        else:
            after = Tree("working tree", before.entries.copy(), self)
        changes = self._changed_paths(left, right, staged, after)
        if not right and not staged:
            changes = self._worktree(changes, before, after, tracked_only)
        return Comparison(
            self.root.name, mode, before, after, sorted(changes, key=lambda d: d.path)
        )
