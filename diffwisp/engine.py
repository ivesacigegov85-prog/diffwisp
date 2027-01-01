"""Build two immutable views, pair local observations, then inspect transitions."""

from __future__ import annotations

from dataclasses import replace
from pathlib import PurePosixPath

from . import __version__, javascript, python
from .diff import DOC_EXT, SOURCE_EXT, excluded, make_diff, test_path
from .git import Comparison, Tree
from .inventory import Inventory
from .messages import Evidence, msg
from .model import (
    Change,
    Finding,
    Report,
    ReviewError,
    Signal,
    Source,
    Unavailable,
    Unit,
    digest,
)
from .plugins import Registry
from .policy import Policy
from .project import MANIFEST, Project, project_file
from .score import delta, order, pair, score
from .transitions import transitions

# Shared ceilings prevent a large change from creating an unbounded report or cache.
TEXT_BUDGET = 24_000_000
DIFF_BUDGET = 15_000


def _analyze(source: Source, registry: Registry, policy: Policy, project: Project):
    ext = PurePosixPath(source.path).suffix.lower()
    custom = registry.languages.get(ext)
    if ext in {".py", ".pyi"}:
        unit = python.analyze(source, policy.complexity)
    elif ext in SOURCE_EXT:
        unit = javascript.analyze(source, policy.complexity)
    elif custom:
        try:
            unit = custom(source)
            if not isinstance(unit, Unit):
                raise ValueError("adapter must return a Unit")
        except Exception as exc:
            raise ReviewError(f"Adapter {ext} failed on {source.path}: {exc}") from exc
    elif project_file(source.path):
        unit = project.parse(source)
    else:
        unit = Unit("Text")
    _run_checks(source, unit, ext, registry, policy)
    return unit


def _run_checks(source, unit, ext, registry, policy):
    for rule, check, suffixes in registry.checks:
        if rule.id in policy.disabled or (suffixes and ext not in suffixes):
            continue
        try:
            for signal in check(source):
                if not isinstance(signal, Signal) or signal.rule != rule.id:
                    raise ValueError(f"Expected a Signal for rule {rule.id}")
                unit.signals.append(signal)
            unit.categories.add(rule.category)
            if unit.language == "Text":
                unit.language = "Plugin"
        except Exception as exc:
            raise ReviewError(f"Rule {rule.id} failed on {source.path}: {exc}") from exc


class Side:
    def __init__(
        self,
        tree: Tree,
        side: str,
        paths: set[str],
        registry: Registry,
        policy: Policy,
        warnings: list[str],
        aliases=None,
    ):
        self.tree, self.side = tree, side
        self.paths = paths
        self.registry, self.policy = registry, policy
        self.warnings, self.aliases = warnings, aliases or {}
        self.project = Project(frozenset(tree.entries))
        self.sources: dict[str, Source] = {}
        self.units: dict[str, Unit] = {}
        self.assessed = set()
        self.invalid = set()
        self.remaining = TEXT_BUDGET
        self.truncated_manifests = False
        self.cache = {}

    def read(self, path):
        if path not in self.cache:
            reason = excluded(path, self.policy)
            if reason:
                raise Unavailable(reason)
            if not self.remaining:
                raise Unavailable("aggregate text budget exceeded")
            text = self.tree.read(path, min(self.policy.max_bytes, self.remaining))
            self.remaining -= len(text.encode("utf-8"))
            self.cache[path] = text
        return self.cache[path]

    def maybe_read(self, path):
        try:
            return self.read(path)
        except Unavailable:
            return None

    def analyze(self, path):
        text = self.read(path)
        source = Source(path, text, self.project.paths, test_path(path))
        try:
            unit = _analyze(source, self.registry, self.policy, self.project)
        except (RecursionError, OverflowError, SyntaxError) as exc:
            raise Unavailable("parser depth or size limit") from exc
        self.sources[path], self.units[path] = source, unit
        if not unit.valid and path in self.paths:
            self.invalid.add(self.aliases.get(path, path))
            if not unit.signals:
                self.warnings.append(
                    f"{path}: nonstandard syntax, no structural assessment ({self.side})."
                )

    def assess(self):
        for path in self.paths & self.units.keys():
            unit = self.units[path]
            self.assessed.update(unit.categories)
            if self.sources[path].is_test and unit.valid and unit.complexity is not None:
                self.assessed.add("tests")

    def _reuse(self, path, previous):
        """Pure language analyzers can share unchanged facts, never contextual signals."""
        if (
            previous is None
            or self.registry.checks
            or path not in previous.units
            or PurePosixPath(path).suffix.lower() not in SOURCE_EXT
            or self.tree.entries[path] != previous.tree.entries[path]
        ):
            return False
        unit = previous.units[path]
        source = previous.sources[path]
        size = len(source.text.encode("utf-8"))
        if size > self.remaining:
            raise Unavailable("aggregate text budget exceeded")
        self.remaining -= size
        self.cache[path] = source.text
        self.sources[path] = replace(source, paths=self.project.paths)
        self.units[path] = replace(unit, signals=unit.signals.copy())
        return True

    def context(self, candidates, previous=None):
        skipped = 0
        for path in candidates:
            if path not in self.tree.entries or path in self.paths:
                continue
            try:
                if not self._reuse(path, previous):
                    self.analyze(path)
            except Unavailable:
                skipped += 1
                if MANIFEST.match(PurePosixPath(path).name):
                    self.project.unresolved = True
        if skipped:
            self.warnings.append(f"{self.side}: {skipped} context file(s) unavailable.")

    def link(self):
        self.project.compare_locks(self.sources, self.units)
        for path, unit in self.units.items():
            if unit.valid:
                self.project.imports(self.sources[path], unit, self.maybe_read, self.units)
        self.invalid.update(self.aliases.get(p, p) for p in self.project.uncertain)
        self.duplicates()

    def duplicates(self):
        seen = {}
        # Prefer unchanged owners so the change is attributed to the new copy.
        for path in sorted(self.units, key=lambda p: (p in self.paths, p)):
            unit = self.units[path]
            for fn in unit.functions:
                if not fn.signature:
                    continue
                key = unit.language, fn.signature
                if key in seen and path in self.paths:
                    other, original = seen[key]
                    unit.emit(
                        "DW202",
                        fn.line,
                        msg("duplicate", fn.name, original.name, other, original.line),
                        f"{fn.name}:{fn.signature}",
                        0.92,
                    )
                else:
                    seen.setdefault(key, (path, fn))

    def routes(self):
        return {
            route
            for unit in self.units.values()
            if unit.language != "Documentation"
            for route in unit.routes
        }

    def documentation(self, other_routes):
        routes = self.routes()
        if not routes and not other_routes:
            return
        for path, unit in self.units.items():
            if unit.language != "Documentation" or not unit.routes:
                continue
            if (
                path in self.paths
                or routes != other_routes
                or any(self.units[p].routes for p in self.paths & self.units.keys())
            ):
                self.assessed.add("documentation")
            for route, line in unit.routes.items():
                if route not in routes:
                    unit.emit(
                        "DW601",
                        line,
                        msg("route", route),
                        route,
                        0.72,
                    )

    def finding(self, path: str, signal: Signal, *, location=None):
        rule = self.registry.rules.get(signal.rule)
        if not rule:
            raise ReviewError(f"Analyzer returned an unregistered rule {signal.rule!r}.")
        canonical = self.aliases.get(path, path)
        key = digest(f"{rule.id}\0{canonical}\0{signal.key}")
        en = signal.evidence.en if isinstance(signal.evidence, Evidence) else signal.evidence
        zh = signal.evidence.zh if isinstance(signal.evidence, Evidence) else ""
        return Finding(
            rule.id,
            rule.title,
            rule.category,
            rule.severity,
            path,
            signal.line,
            location or self.side,
            en,
            signal.confidence,
            signal.confirmed,
            rule.fix,
            rule.acceptance,
            key,
            evidence_zh=zh,
        )

    def findings(self):
        result = []
        for path, unit in self.units.items():
            for signal in unit.signals:
                if signal.rule in self.policy.disabled:
                    continue
                if path not in self.paths and signal.rule not in {
                    "DW102",
                    "DW103",
                    "DW104",
                    "DW107",
                    "DW109",
                    "DW305",
                    "DW601",
                }:
                    continue
                result.append(self.finding(path, signal))
        return result

    def metric(self, name):
        relevant = [
            self.units[p]
            for p in sorted(self.paths & self.units.keys())
            if self.units[p].complexity is not None
        ]
        if not relevant:
            return None
        if name == "complexity":
            return sum(u.complexity for u in relevant)
        return sum(f.test for u in relevant for f in u.functions)


def _context_priority(path, registry):
    p = PurePosixPath(path)
    if MANIFEST.match(p.name) or p.name == "package-lock.json":
        return 0
    if p.suffix.lower() in DOC_EXT:
        return 1 if p.stem.lower() == "readme" else 3
    suffix = p.suffix.lower()
    if suffix in SOURCE_EXT or suffix in registry.languages:
        return 4 if test_path(path) else 2
    return None


def _context(comparison, deltas, policy, registry, warnings):
    all_paths = comparison.before.entries.keys() | comparison.after.entries.keys()
    changed = {p for d in deltas for p in (d.path, d.old_path) if p}
    candidates = []
    for path in all_paths - changed:
        if (
            not excluded(path, policy)
            and (priority := _context_priority(path, registry)) is not None
        ):
            candidates.append((priority, path))
    candidates.sort()
    if len(candidates) > policy.max_context:
        warnings.append(
            f"Context limited to {policy.max_context} of {len(candidates)} candidate files. "
            "Cross-file checks are partial."
        )
    cutoff = candidates[policy.max_context :]
    return [p for _, p in candidates[: policy.max_context]], bool(cutoff and cutoff[0][0] == 0)


def _impact(old, new, left, right):
    # Don't score existing issues in unchanged context. Only keep contextual
    # findings added or cleared by this comparison, on both sides symmetrically.
    old_keys = {f.fingerprint for f in left if f.path not in old.paths}
    new_keys = {f.fingerprint for f in right if f.path not in new.paths}
    common = old_keys & new_keys
    return (
        [f for f in left if f.fingerprint not in common],
        [f for f in right if f.fingerprint not in common],
    )


def _metrics(left, right, cov_before, cov_after):
    result = {}
    for name in ("complexity", "tests"):
        a, b = left.metric(name), right.metric(name)
        if a is None and not left.paths and b is not None:
            a = 0
        if b is None and not right.paths and a is not None:
            b = 0
        result[name] = {"before": a, "after": b, "delta": delta(a, b)}
    result["dependencies"] = _dependency_metric(left, right)
    result["coverage"] = {
        "before": cov_before,
        "after": cov_after,
        "delta": delta(cov_before, cov_after),
    }
    return result


def _dependency_metric(left, right):
    a, b = left.project.dependencies(), right.project.dependencies()
    if left.truncated_manifests or right.truncated_manifests:
        a = b = None
    x, y = len(a) if a is not None else None, len(b) if b is not None else None
    known = a is not None and b is not None
    return {
        "before": x,
        "after": y,
        "delta": delta(x, y),
        "added": sorted(b - a) if known else None,
        "removed": sorted(a - b) if known else None,
    }


def _changed_file(d, change, old, new, remaining):
    before = old.read(d.old_path) if d.old_path else ""
    after = new.read(d.path) if d.kind != "deleted" else ""
    used = make_diff(change, before, after, old.policy, remaining)
    if d.old_path:
        old.analyze(d.old_path)
    if d.kind != "deleted":
        new.analyze(d.path)
    unit = new.units.get(d.path) or old.units[d.old_path]
    change.language = unit.language
    if unit.language == "Text":
        change.skipped = "diff only, no language adapter"
    return used


def _skip_file(change, reason, old, new):
    change.skipped = reason
    change.diff_available = bool(change.hunks)
    for side, path in ((old, change.old_path), (new, change.path)):
        side.units.pop(path, None)
        side.sources.pop(path, None)
        side.invalid.add(change.path)
        if path and MANIFEST.match(PurePosixPath(path).name):
            side.project.unresolved = True


def _scan_files(files, old, new, warnings):
    changes, remaining = [], DIFF_BUDGET
    count_readable = 0
    for d in files:
        change = Change(d.path, d.old_path, d.kind)
        changes.append(change)
        try:
            for path in (d.old_path, d.path):
                if path and (reason := excluded(path, new.policy)):
                    raise Unavailable(reason)
            if count_readable >= new.policy.max_files:
                raise Unavailable("changed file limit reached")
            count_readable += 1
            remaining -= _changed_file(d, change, old, new, remaining)
        except Unavailable as exc:
            _skip_file(change, str(exc), old, new)
    if count := sum(bool(c.skipped) for c in changes):
        warnings.append(f"{count} file(s) skipped or diff-only. See Changes for reasons.")
    if any(c.truncated for c in changes):
        warnings.append(
            "One or more diff previews are limited. Analysis uses the complete readable source."
        )
    return changes


def _link_context(comparison, old, new):
    if not comparison.deltas:
        return
    candidates, incomplete = _context(
        comparison, comparison.deltas, new.policy, new.registry, new.warnings
    )
    old.context(candidates)
    new.context(candidates, old)
    for side in (old, new):
        side.truncated_manifests = incomplete
        side.assess()
        side.link()
    old.documentation(new.routes())
    new.documentation(old.routes())


def _assessed_categories(side, regressions, metrics):
    active = {r.category for r in side.registry.rules.values() if r.id not in side.policy.disabled}
    observed = side.assessed | {f.category for f in regressions}
    if metrics["coverage"][side.side] is not None:
        observed.add("tests")
    return observed & active


def _scores(old, new, prior, current, regressions, metrics):
    policy, rules = new.policy, new.registry.rules
    a = score(prior, _assessed_categories(old, regressions, metrics), policy, rules)
    b = score(current + regressions, _assessed_categories(new, regressions, metrics), policy, rules)
    same_scope = all(
        a["categories"][c]["status"] == b["categories"][c]["status"] for c in policy.weights
    )
    comparable = bool(same_scope and a["assessed_weight"] and not old.invalid and not new.invalid)
    if not comparable and a["total"] is not None and b["total"] is not None:
        new.warnings.append(
            "Score scopes or parse completeness differ. The score delta is unassessed."
        )
    return {
        "before": a,
        "after": b,
        "comparable": comparable,
        "delta": delta(a["total"], b["total"]) if comparable else None,
    }


def review(
    comparison: Comparison,
    *,
    policy: Policy | None = None,
    registry: Registry | None = None,
    inventory: Inventory | None = None,
    coverage_before: float | None = None,
    coverage_after: float | None = None,
) -> Report:
    policy, registry = policy or Policy(), registry or Registry()
    warnings = []
    files = comparison.deltas
    renames = {d.old_path: d.path for d in files if d.kind == "renamed"}
    old = Side(
        comparison.before,
        "before",
        {d.old_path for d in files if d.old_path},
        registry,
        policy,
        warnings,
        renames,
    )
    new = Side(
        comparison.after,
        "after",
        {d.path for d in files if d.kind != "deleted"},
        registry,
        policy,
        warnings,
    )
    old.project.inventory = new.project.inventory = inventory or Inventory()
    changes = _scan_files(files, old, new, warnings)
    _link_context(comparison, old, new)
    prior, current = _impact(old, new, old.findings(), new.findings())
    paired = pair(prior, current, old.invalid, new.invalid, renames)
    metrics = _metrics(old, new, coverage_before, coverage_after)
    regressions = transitions(changes, old, new, metrics["coverage"])
    all_findings = sorted(paired + regressions, key=order)
    summary = _scores(old, new, prior, current, regressions, metrics)
    config = policy.to_dict() | {
        "plugins": registry.loaded,
        "inventories": old.project.inventory.summary(),
    }
    return Report(
        __version__,
        comparison.name,
        comparison.mode,
        comparison.before.label,
        comparison.after.label,
        config,
        changes,
        all_findings,
        summary,
        metrics,
        warnings,
    )
