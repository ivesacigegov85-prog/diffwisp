"""Deterministic pairing, confidence-adjusted deductions and explicit denominators."""

from __future__ import annotations

from collections import defaultdict, deque
from decimal import ROUND_HALF_UP, Decimal

from .model import SEVERITIES, Finding
from .policy import Policy


def pair(
    before: list[Finding],
    after: list[Finding],
    invalid_before: set[str],
    invalid_after: set[str],
    renamed: dict[str, str],
) -> list[Finding]:
    """Pair occurrences one-to-one in source order, not by raw line number."""
    old = defaultdict(deque)
    for f in sorted(before, key=lambda f: (f.path, f.line)):
        old[f.fingerprint].append(f)
    result = []
    for f in sorted(after, key=lambda f: (f.path, f.line)):
        if old[f.fingerprint]:
            prior = old[f.fingerprint].popleft()
            prior.status = f.status = "existing"
            f.previous_path, f.previous_line = prior.path, prior.line
        elif f.path in invalid_before and f.rule not in {"DW101", "DW306"}:
            f.status = "unverified"
        result.append(f)
    for group in old.values():
        for prior in group:
            path = renamed.get(prior.path, prior.path)
            prior.status = "unverified" if path in invalid_after else "resolved"
            result.append(prior)
    return sorted(result, key=order)


def order(f: Finding):
    return (
        ("new", "unverified", "existing", "resolved").index(f.status),
        SEVERITIES.index(f.severity),
        not f.confirmed,
        -f.confidence,
        f.path,
        f.line,
        f.rule,
    )


def points(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def score(issues: list[Finding], assessed: set[str], policy: Policy, rules: dict):
    categories = {}
    by_category = defaultdict(list)
    for issue in sorted(issues, key=order):
        by_category[issue.category].append(issue)
    available, earned = 0, Decimal()
    for name, weight in policy.weights.items():
        group = by_category[name]
        active = weight > 0 and (name in assessed or group)
        left = Decimal(weight)
        details = []
        if active:
            available += weight
            for f in group:
                cost = policy.penalties.get(f.rule, rules[f.rule].cost)
                raw = points(Decimal(cost) * Decimal(str(f.confidence)))
                loss = min(raw, left)
                left -= loss
                f.deduction = float(loss)
                details.append(
                    {
                        "rule": f.rule,
                        "path": f.path,
                        "line": f.line,
                        "side": f.side,
                        "reason": f.evidence,
                        "reason_zh": f.evidence_zh,
                        "cost": cost,
                        "confidence": f.confidence,
                        "deducted": float(loss),
                        "capped": loss < raw,
                        "fingerprint": f.fingerprint,
                    }
                )
            earned += left
        categories[name] = {
            "weight": weight,
            "earned": float(left) if active else None,
            "status": "assessed" if active else "disabled" if not weight else "unassessed",
            "deductions": details,
        }
    return {
        "total": float(points(earned * 100 / available)) if available else None,
        "earned": float(earned) if available else None,
        "assessed_weight": available,
        "categories": categories,
    }


def delta(a, b):
    return round(b - a, 2) if a is not None and b is not None else None
