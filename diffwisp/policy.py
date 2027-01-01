"""Policies are explicit data. A reviewed checkout never chooses executable code."""

import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .model import WEIGHTS, ReviewError


@dataclass(frozen=True)
class Policy:
    weights: dict[str, int] = field(default_factory=lambda: WEIGHTS.copy())
    penalties: dict[str, int] = field(default_factory=dict)
    disabled: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    complexity: int = 12
    churn: int = 80
    max_bytes: int = 512_000
    max_files: int = 400
    max_context: int = 250
    max_diff_lines: int = 600
    context: int = 3
    include_source: bool = True

    def to_dict(self):
        return asdict(self)


LIMITS = {
    "complexity": (1, 1000),
    "churn": (2, 100000),
    "max_bytes": (128, 5_000_000),
    "max_files": (1, 5000),
    "max_context": (0, 2500),
    "max_diff_lines": (1, 10000),
    "context": (0, 12),
}


def _value(key, value, rules):
    if key in LIMITS:
        lo, hi = LIMITS[key]
        if type(value) is not int or not lo <= value <= hi:
            raise ReviewError(f"{key} must be an integer in {lo}..{hi}.")
    elif key in ("weights", "penalties"):
        _mapping(key, value, WEIGHTS if key == "weights" else rules)
    elif key in ("disabled", "exclude"):
        return _strings(key, value, rules)
    elif key != "include_source" or type(value) is not bool:
        raise ReviewError(f"Invalid policy entry: {key}")
    return value


def _mapping(key, value, choices):
    if not isinstance(value, dict) or any(
        k not in choices or type(n) is not int or not 0 <= n <= 100 for k, n in value.items()
    ):
        raise ReviewError(f"Invalid {key}. Use known names with integer values in 0..100.")


def _strings(key, value, rules):
    if not isinstance(value, list) or any(
        not isinstance(v, str) or not v or (key == "disabled" and v not in rules) for v in value
    ):
        raise ReviewError(f"Invalid {key}. Check names and list syntax.")
    return tuple(value)


def load_policy(path: Path | None, rules: dict, no_source=False) -> Policy:
    if not path:
        return Policy(include_source=not no_source)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise ReviewError(f"Cannot read policy {path}: {exc}") from exc
    data = {k: _value(k, v, rules) for k, v in data.items()}
    data["weights"] = WEIGHTS | data.get("weights", {})
    if sum(data["weights"].values()) != 100:
        raise ReviewError("Dimension weights must sum to 100.")
    if no_source:
        data["include_source"] = False
    return Policy(**data)
