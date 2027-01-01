"""Stable values shared by scanners, third-party extensions and reporting."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from .messages import Evidence

WEIGHTS = {
    "correctness": 30,
    "maintainability": 20,
    "reliability": 20,
    "tests": 15,
    "performance": 10,
    "documentation": 5,
}
SEVERITIES = ("error", "warning", "info")


class ReviewError(Exception):
    """An actionable input, configuration, Git or extension error."""


class Unavailable(Exception):
    """A specific input could not be read or analyzed safely."""


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:24]


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    category: str
    severity: str
    cost: int
    fix: str
    acceptance: str

    def __post_init__(self):
        if not re.fullmatch(r"[A-Z][A-Z0-9]{1,9}\d{3}", self.id):
            raise ValueError(f"Invalid rule id {self.id!r}")
        if self.category not in WEIGHTS or self.severity not in SEVERITIES:
            raise ValueError(f"Invalid category or severity in {self.id}")
        if type(self.cost) is not int or not 0 <= self.cost <= 100:
            raise ValueError(f"Invalid point cost in {self.id}")
        if not all((self.title, self.fix, self.acceptance)):
            raise ValueError("Each rule needs a title, a fix and an acceptance criterion.")


@dataclass(frozen=True)
class Source:
    """A read-only, repository-relative, UTF-8 input. Line numbers are one-based."""

    path: str
    text: str
    paths: frozenset[str]
    is_test: bool = False


@dataclass(frozen=True)
class Signal:
    rule: str
    line: int
    evidence: str | Evidence
    key: str
    confidence: float = 1.0
    confirmed: bool = False

    def __post_init__(self):
        if not 0 < self.confidence <= 1 or self.line < 1 or not self.key or not self.evidence:
            raise ValueError("Signals require evidence, identity, positive line and confidence.")
        if self.confirmed and self.confidence < 1:
            raise ValueError("Confirmed observations require certainty.")


@dataclass(frozen=True)
class Function:
    name: str
    line: int
    signature: str = ""
    public: bool = False
    test: bool = False
    assertions: int = 0
    decisions: int = 0
    stub: bool = False


@dataclass(frozen=True)
class Import:
    name: str
    line: int
    symbol: str = ""
    optional: bool = False
    alias: str = ""


@dataclass(frozen=True)
class MethodCall:
    receiver: str
    method: str
    line: int


@dataclass
class Unit:
    """Facts for one source file. None means a metric was not measured."""

    language: str
    signals: list[Signal] = field(default_factory=list)
    functions: list[Function] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)
    complexity: int | None = None
    semantic_hash: str = ""
    routes: dict[str, int] = field(default_factory=dict)
    categories: set[str] = field(default_factory=set)
    valid: bool = True
    exports: set[str] | None = None
    classes: dict[str, set[str]] = field(default_factory=dict)
    calls: list[MethodCall] = field(default_factory=list)

    def emit(self, *args, **kwargs):
        self.signals.append(Signal(*args, **kwargs))


@dataclass
class Finding:
    rule: str
    title: str
    category: str
    severity: str
    path: str
    line: int
    side: str
    evidence: str
    confidence: float
    confirmed: bool
    fix: str
    acceptance: str
    fingerprint: str
    status: str = "new"
    deduction: float = 0
    previous_line: int | None = None
    previous_path: str | None = None
    evidence_zh: str = ""


@dataclass
class Change:
    path: str
    old_path: str | None
    kind: str
    additions: int = 0
    deletions: int = 0
    hunks: list[dict[str, Any]] = field(default_factory=list)
    language: str = ""
    skipped: str = ""
    truncated: bool = False
    diff_available: bool = True
    counts_available: bool = False


@dataclass
class Report:
    version: str
    repository: str
    mode: str
    base: str
    head: str
    policy: dict
    changes: list[Change]
    findings: list[Finding]
    scores: dict
    metrics: dict
    warnings: list[str]
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        return asdict(self)

    def introduced(self, confirmed_only=False) -> list[Finding]:
        return [
            f for f in self.findings if f.status == "new" and (f.confirmed or not confirmed_only)
        ]


Analyzer = Callable[[Source], Unit]
Checker = Callable[[Source], list[Signal]]
Reporter = Callable[[Report], str]
