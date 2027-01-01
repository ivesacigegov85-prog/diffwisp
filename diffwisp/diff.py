"""Build bounded, side-aware views. No line of source is necessary for scoring."""

from __future__ import annotations

import difflib
import re
from pathlib import PurePosixPath

from .messages import msg
from .model import Change, Unit, digest
from .policy import Policy

SECRET = re.compile(
    r"""(?ix)(?:\b(?:[\w-]{1,48})?(?:api[-_]?key|token|secret|password|passwd|private[-_]?key|access[-_]?key|"""
    r"""authorization|credentials?|client[-_]?secret)\b['"]?\s*[:=]|"""
    r"""(?:https?://[^/\s]+:[^/\s]+@)|(?:\b(?:gh[pousr]_|github_pat_|sk-|AKIA)[\w-]{12,})|"""
    r"""-----BEGIN [A-Z ]*PRIVATE KEY-----|\bBearer\s+[a-z0-9._~-]{8,})"""
)
PRIVATE_BLOCK = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S
)
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]")
IGNORE_PARTS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "vendor",
    ".next",
    ".diffwisp",
    ".codex-attachments",
    "diffwisp-reports",
    ".tox",
    ".mypy_cache",
}
SOURCE_EXT = {".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts"}
DOC_EXT = {".md", ".mdx", ".rst"}
CONFIG_EXT = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".properties", ".env"}
LOCK_NAMES = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "uv.lock"}


def test_path(path: str) -> bool:
    p = PurePosixPath(path.lower())
    return bool(
        set(p.parts[:-1]) & {"test", "tests", "__tests__", "spec"}
        or re.search(r"(^test_|^test\.|_test\.|\.test\.|\.spec\.)", p.name)
    )


def excluded(path: str, policy: Policy) -> str:
    from fnmatch import fnmatchcase

    p = PurePosixPath(path)
    if (
        p.name.lower() == ".env"
        or (
            p.name.lower().startswith(".env.")
            and p.name not in {".env.sample", ".env.example", ".env.template"}
        )
        or p.suffix.lower() in {".key", ".pem", ".p12", ".pfx", ".jks"}
        or p.name in {"id_rsa", "id_ed25519", ".npmrc"}
    ):
        return "sensitive file"
    if set(p.parts) & IGNORE_PARTS or p.name.endswith((".min.js", ".map")):
        return "generated or vendored path"
    if any(fnmatchcase(path, pattern) for pattern in policy.exclude):
        return "excluded by policy"
    return ""


def clean(value: str) -> str:
    return CONTROL.sub("\ufffd", value)


def _display(text: str) -> list[str]:
    def mask(match):
        return "\n".join("[redacted]" for _ in match.group().split("\n"))

    lines = PRIVATE_BLOCK.sub(mask, text).split("\n")
    return [
        "[redacted]" if SECRET.search(s) else clean(s[:800]) + ("…" if len(s) > 800 else "")
        for s in lines
    ]


def _lines(text: str) -> list[str]:
    # Git numbers only LF-delimited records. str.splitlines also splits Unicode
    # separators and form feeds that can legitimately occur inside source strings.
    records = text.split("\n")
    last = records.pop()
    return [line + "\n" for line in records] + ([last] if last else [])


def _rows(group, left, right):
    for tag, a, b, c, d in group:
        if tag == "equal":
            for i in range(a, b):
                yield {"kind": "context", "old": i + 1, "new": c + i - a + 1, "text": left[i]}
        if tag in ("replace", "delete"):
            for i in range(a, b):
                yield {"kind": "delete", "old": i + 1, "new": None, "text": left[i]}
        if tag in ("replace", "insert"):
            for i in range(c, d):
                yield {"kind": "add", "old": None, "new": i + 1, "text": right[i]}


def make_diff(change: Change, before: str, after: str, policy: Policy, budget: int):
    """The displayed diff may be truncated. Compute counts on the full sequence."""
    old, new = _lines(before), _lines(after)
    change.diff_available = policy.include_source
    if len(old) * len(new) > 120_000_000:
        # A pathological match may cost quadratic time. Do not fabricate counts.
        change.diff_available = False
        change.truncated = True
        return 0
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=max(len(old), len(new)) > 1500)
    changes = [op for op in matcher.get_opcodes() if op[0] != "equal"]
    change.counts_available = True
    change.additions = sum(j2 - j1 for _, _, _, j1, j2 in changes)
    change.deletions = sum(i2 - i1 for _, i1, i2, _, _ in changes)
    if not policy.include_source or not changes:
        return 0
    left, right = _display(before), _display(after)
    used = 0
    for group in matcher.get_grouped_opcodes(policy.context):
        rows = []
        for row in _rows(group, left, right):
            if used >= min(policy.max_diff_lines, budget):
                change.truncated = True
                break
            rows.append(row)
            used += 1
        if rows:
            change.hunks.append(
                {"old_start": group[0][1] + 1, "new_start": group[0][3] + 1, "lines": rows}
            )
        if change.truncated:
            break
    return used


TODO = re.compile(r"\b(TODO|FIXME|HACK|XXX)\b", re.I)
ENDPOINT = re.compile(r"^(?:https?://|(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?$|localhost:)", re.I)
SETTING = re.compile(
    r"(?:^|_)(?:base_?url|endpoint|host|uri|url|dsn|server|token|api_?key|password|secret|port)$",
    re.I,
)


def marker(unit: Unit, comment: str, line: int):
    for offset, text in enumerate(comment.splitlines()):
        match = TODO.search(text)
        if match:
            unit.emit(
                "DW204",
                line + offset,
                msg("marker", match[1].upper()),
                digest(text.strip()),
                confirmed=True,
            )


def setting(unit: Unit, name: str, value, line: int):
    snake = re.sub(r"([a-z])([A-Z])", r"\1_\2", name)
    if not SETTING.search(snake):
        return
    if (
        isinstance(value, str)
        and len(value) >= 4
        and (ENDPOINT.search(value) or re.search(r"token|secret|password|api_?key", snake, re.I))
    ) or (name.lower().endswith("port") and type(value) is int and value > 0):
        unit.emit(
            "DW304",
            line,
            msg("setting", name),
            name,
            0.8,
        )
