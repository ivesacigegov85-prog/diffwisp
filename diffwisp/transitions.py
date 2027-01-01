"""Signals that require a comparison, including evidence on the deleted side."""

from collections import Counter
from typing import TYPE_CHECKING

from .messages import msg
from .model import Change, Finding, Function, Signal

if TYPE_CHECKING:
    from .engine import Side


def _replacement(before: Function, after: Function):
    if before.test and before.assertions and not after.assertions:
        return Signal(
            "DW402",
            after.line,
            msg("assertions", before.name, before.assertions),
            before.name,
            0.96 if after.stub else 0.88,
        )
    if not before.test and not before.stub and after.stub:
        return Signal(
            "DW307",
            after.line,
            msg("stub", before.name),
            before.name,
            0.93,
        )
    return None


def _removed(fn: Function):
    if fn.test:
        return Signal(
            "DW401",
            fn.line,
            msg("test_removed", fn.name),
            fn.name,
            0.94,
        )
    return Signal(
        "DW106",
        fn.line,
        msg("removed", fn.name),
        fn.name,
        0.78,
    )


def _contracts(side: "Side"):
    return Counter(
        (f.test, f.name)
        for path in side.paths
        if path in side.units
        for f in side.units[path].functions
        if f.public or f.test
    )


def _observations(change: Change, old: "Side", new: "Side", missing: Counter):
    prior = old.units.get(change.old_path)
    current = new.units.get(change.path)
    if change.skipped or not prior or not prior.valid or (current and not current.valid):
        return
    yield from _mechanical_change(change, prior, current, new.policy.churn)
    yield from _function_changes(prior, current, missing)
    yield from _removed_file(change, old, prior)


def _mechanical_change(change, prior, current, churn):
    if (
        current
        and prior.semantic_hash
        and prior.semantic_hash == current.semantic_hash
        and change.additions + change.deletions >= churn
    ):
        yield (
            "after",
            Signal(
                "DW205",
                1,
                msg("churn", change.additions + change.deletions),
                "churn",
                0.83,
            ),
        )


def _function_changes(prior, current, missing):
    now = {(f.test, f.name): f for f in current.functions} if current else {}
    for fn in prior.functions:
        key = fn.test, fn.name
        match = now.get(key)
        if match and (not fn.public or match.public):
            if signal := _replacement(fn, match):
                yield "after", signal
        elif (fn.public or fn.test) and missing[key]:
            missing[key] -= 1
            yield "before", _removed(fn)


def _removed_file(change, old, prior):
    if (
        change.kind == "deleted"
        and old.sources[change.old_path].is_test
        and prior.complexity is not None
        and not any(f.test for f in prior.functions)
    ):
        yield (
            "before",
            Signal(
                "DW401",
                1,
                msg("test_file"),
                "deleted-file",
                0.7,
            ),
        )


def transitions(changes: list[Change], old: "Side", new: "Side", coverage: dict) -> list[Finding]:
    results = []
    # Count occurrences so a move is quiet but removing one of two identically
    # named tests still produces one observation.
    missing = _contracts(old) - _contracts(new)
    for change in changes:
        for side, signal in _observations(change, old, new, missing):
            if signal.rule in new.policy.disabled:
                continue
            path = change.old_path if side == "before" else change.path
            results.append(new.finding(path, signal, location=side))
    if (coverage["delta"] or 0) < 0 and "DW404" not in new.policy.disabled:
        signal = Signal(
            "DW404",
            1,
            msg("coverage", coverage["before"], coverage["after"]),
            "coverage",
            0.9,
        )
        results.append(new.finding("<coverage>", signal, location="metric"))
    return results
