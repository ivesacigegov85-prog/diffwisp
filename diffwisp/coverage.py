"""Read existing line coverage. Never run a test or infer coverage from test counts."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from xml.etree import ElementTree

from .model import ReviewError


def _percent(hit, total):
    if any(type(x) not in (float, int) or not math.isfinite(x) for x in (hit, total)):
        raise ValueError("non-numeric coverage")
    if total < 0 or not 0 <= hit <= total:
        raise ValueError("invalid line counts")
    return round(100 * hit / total, 2) if total else None


def _json(data):
    obj = json.loads(data)
    if "totals" in obj:
        return _percent(obj["totals"]["covered_lines"], obj["totals"]["num_statements"])
    lines = obj["total"]["lines"]
    return _percent(lines["covered"], lines["total"])


def _cobertura(data):
    # Only Cobertura's root attributes are needed. Do not process a DTD.
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", data, re.I):
        raise ValueError("XML DTDs and entities are not supported")
    root = ElementTree.fromstring(data)
    if root.tag != "coverage":
        raise ValueError("expected Cobertura coverage XML")
    if "lines-valid" in root.attrib:
        return _percent(int(root.attrib["lines-covered"]), int(root.attrib["lines-valid"]))
    return _percent(float(root.attrib["line-rate"]), 1)


def _lcov(data):
    hits = {}
    name = None
    for line in data.splitlines():
        if line.startswith("SF:"):
            name = line[3:]
        elif line == "end_of_record":
            name = None
        elif line.startswith("DA:"):
            if not name:
                raise ValueError("LCOV line without a source record")
            number, count, *_ = line[3:].split(",")
            row, times = int(number), int(count)
            if row < 1 or times < 0:
                raise ValueError("LCOV line and execution count out of range")
            key = name, row
            hits[key] = hits.get(key, False) or times > 0
    return _percent(sum(hits.values()), len(hits))


def read_coverage(path: Path | None) -> float | None:
    if not path:
        return None
    try:
        with path.open("rb") as f:
            raw = f.read(32_000_001)
        if len(raw) > 32_000_000:
            raise ValueError("maximum report size is 32 MB")
        data = raw.decode("utf-8-sig").strip()
        if data.startswith("{"):
            return _json(data)
        if data.startswith("<"):
            return _cobertura(data)
        if re.search(r"^SF:", data, re.M):
            return _lcov(data)
        raise ValueError("use coverage.py JSON, Istanbul summary, LCOV or Cobertura XML")
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        ElementTree.ParseError,
        OverflowError,
        RecursionError,
    ) as exc:
        raise ReviewError(f"Invalid line coverage report {path}: {exc}") from exc
