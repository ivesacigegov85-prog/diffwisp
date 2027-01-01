"""Explicit, checkout-local baselines for worktrees that already contain edits.

Keep a reference to HEAD and only the uncommitted overlay. Never create Git
objects, modify the index, write to tracked paths or read a supplied plugin.
"""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from .diff import excluded
from .engine import TEXT_BUDGET
from .git import Comparison, Delta, Entry, Repository, Tree
from .model import ReviewError, Unavailable
from .policy import Policy

VERSION = "diffwisp-snapshot-1"
MAX_FILE = 64_000_000
NAME = re.compile(r"[a-zA-Z0-9_-]{1,48}")
REVISION = re.compile(r"[a-f0-9]{40}(?:[a-f0-9]{24})?")


def _folder(repo: Repository) -> Path:
    gitdir = Path(repo.git("rev-parse", "--absolute-git-dir").decode().rstrip("\r\n")).resolve()
    directory = gitdir / "diffwisp"
    if directory.is_symlink() or directory.resolve().parent != gitdir:
        raise ReviewError("Expected a private snapshot directory inside Git metadata.")
    return directory


def _file(repo, name):
    if not NAME.fullmatch(name):
        raise ReviewError("Use 1–48 letters, digits, dashes or underscores for a snapshot name.")
    path = _folder(repo) / f"snapshot-{name}.json"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ReviewError("Snapshot must be a regular file.")
    return path


def _capture(work, policy):
    # A rename is represented by a tombstone plus the new working-tree text.
    overlay = dict.fromkeys(work.before.entries.keys() - work.after.entries.keys())
    skipped = []
    remaining, count = TEXT_BUDGET, 0
    for item in work.deltas:
        path = item.path
        if path not in work.after.entries:
            continue
        if excluded(path, policy):
            skipped.append(path)
            continue
        count += 1
        if count > policy.max_files:
            raise ReviewError("Too many uncommitted files for the snapshot policy.")
        try:
            text = work.after.read(path, policy.max_bytes)
        except Unavailable:
            skipped.append(path)
            continue
        remaining -= len(text.encode("utf-8"))
        if remaining < 0:
            raise ReviewError("Uncommitted text exceeds the 24 MB snapshot budget.")
        overlay[path] = text
    return dict(sorted(overlay.items())), sorted(skipped)


def _store(path, data, replace):
    if len(data) > MAX_FILE:
        raise ReviewError("Snapshot exceeds the 64 MB storage limit.")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".saving-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        if replace:
            os.replace(tmp, path)
        else:
            # A concurrent capture cannot silently replace this name.
            os.link(tmp, path)
    except FileExistsError as exc:
        raise ReviewError("Snapshot already exists. Choose another name or use --replace.") from exc
    finally:
        Path(tmp).unlink(missing_ok=True)


def save(repo: Repository, name: str, policy: Policy, *, coverage=None, replace=False):
    path = _file(repo, name)
    if path.exists():
        if not replace:
            raise ReviewError(f"Snapshot {name!r} already exists. Use --replace or another name.")
        _load(repo, name)
    work = repo.compare()
    overlay, skipped = _capture(work, policy)
    record = {
        "format": VERSION,
        "name": name,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "base": "" if work.before.label == "empty tree" else work.before.label,
        "overlay": overlay,
        "skipped": skipped,
        "coverage": coverage,
    }
    data = json.dumps(record, ensure_ascii=False, allow_nan=False).encode("utf-8")
    _store(path, data, replace)
    return record


def _check_path(path):
    if not isinstance(path, str) or any(p in ("", ".", "..") for p in path.split("/")):
        raise ValueError("invalid snapshot path")
    path.encode("utf-8")


def _percentage(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 100


def _validate(record, name):
    if record["format"] != VERSION or record["name"] != name:
        raise ValueError("unknown snapshot format or name")
    if record["base"] != "" and not REVISION.fullmatch(record["base"]):
        raise ValueError("invalid Git baseline")
    if not isinstance(record["created"], str) or not isinstance(record["skipped"], list):
        raise ValueError("invalid snapshot metadata")
    datetime.fromisoformat(record["created"])
    value = record["coverage"]
    if value is not None and not _percentage(value):
        raise ValueError("invalid line coverage")
    _validate_overlay(record["overlay"], record["skipped"])


def _validate_overlay(overlay, skipped):
    if not isinstance(overlay, dict):
        raise ValueError("invalid snapshot overlay")
    remaining = TEXT_BUDGET
    for path, content in overlay.items():
        _check_path(path)
        if content is None:
            continue
        if not isinstance(content, str):
            raise ValueError("invalid snapshot source")
        remaining -= len(content.encode("utf-8"))
        if remaining < 0:
            raise ValueError("snapshot budget exceeded")
    for path in skipped:
        _check_path(path)


def _load(repo, name):
    path = _file(repo, name)
    if not path.exists():
        raise ReviewError(f"No snapshot {name!r}. Create it with diffwisp snapshot --name {name}.")
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_FILE + 1)
        if len(data) > MAX_FILE:
            raise ValueError("file too large")
        record = json.loads(data)
        _validate(record, name)
        return record
    except (KeyError, TypeError, ValueError, RecursionError, OverflowError) as exc:
        raise ReviewError(f"Invalid snapshot {name!r}: {exc}") from exc


def names(repo):
    for path in sorted(_folder(repo).glob("snapshot-*.json")):
        name = path.stem.removeprefix("snapshot-")
        if NAME.fullmatch(name) and path.is_file() and not path.is_symlink():
            yield name


def forget(repo, name):
    _load(repo, name)
    _file(repo, name).unlink()


def _baseline(repo, record):
    oid = record["base"]
    tree = repo.tree(repo.resolve(oid) if oid else "")
    tree.label = "snapshot/" + record["name"] + " · " + record["created"]
    for path, content in record["overlay"].items():
        if content is None:
            tree.entries.pop(path, None)
        else:
            tree.entries[path] = Entry("100644", data=content.encode("utf-8"))
    for path in record["skipped"]:
        tree.entries[path] = Entry("omitted")
    return tree


def _matches(path: str, before: Tree, after: Tree, policy: Policy):
    old, new = before.entries[path], after.entries[path]
    if old == new:
        return True
    if old.data is None or excluded(path, policy):
        return False
    try:
        text = after.read(path, policy.max_bytes)
    except Unavailable:
        return False
    if old.data != text.encode("utf-8"):
        return False
    # Reuse an already captured exact match as stable context.
    after.entries[path] = old
    return True


def _deltas(before, work, policy):
    current = work.after
    old, new = before.entries.keys(), current.entries.keys()
    removed, added = old - new, new - old
    result = []
    for d in work.deltas:
        if d.kind == "renamed" and d.old_path in removed and d.path in added:
            removed.remove(d.old_path)
            added.remove(d.path)
            result.append(d)
    result.extend(Delta("added", name, None) for name in added)
    result.extend(Delta("deleted", name, name) for name in removed)
    for path in old & new:
        if not _matches(path, before, current, policy):
            result.append(Delta("modified", path, path))
    return sorted(result, key=lambda d: d.path)


def compare(repo: Repository, name: str, policy: Policy):
    record = _load(repo, name)
    before = _baseline(repo, record)
    work = repo.compare()
    changes = _deltas(before, work, policy)
    return (
        Comparison(work.name, "snapshot", before, work.after, changes),
        record["coverage"],
    )
