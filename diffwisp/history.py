"""Opt-in SQLite ledger. Never persist source, prompts or individual findings."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .model import Report, ReviewError

TABLE = """CREATE TABLE IF NOT EXISTS reviews(
    id INTEGER PRIMARY KEY,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    repository TEXT NOT NULL,
    comparison TEXT NOT NULL,
    base TEXT NOT NULL,
    head TEXT NOT NULL,
    score_before REAL,
    score_after REAL,
    weight INTEGER NOT NULL,
    new_findings INTEGER NOT NULL,
    resolved INTEGER NOT NULL,
    version TEXT NOT NULL,
    metrics TEXT NOT NULL
)"""


def record(path: Path, report: Report):
    if path.is_symlink():
        raise ReviewError("Refusing to write history through a symlink.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600)
    metrics = {
        k: {name: v[name] for name in ("before", "after", "delta")}
        for k, v in report.metrics.items()
    }
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute(TABLE)
        db.execute(
            """INSERT INTO reviews(repository,comparison,base,head,score_before,score_after,
                    weight,new_findings,resolved,version,metrics) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                report.repository,
                report.mode,
                report.base,
                report.head,
                report.scores["before"]["total"],
                report.scores["after"]["total"],
                report.scores["after"]["assessed_weight"],
                len(report.introduced()),
                sum(f.status == "resolved" for f in report.findings),
                report.version,
                json.dumps(metrics, separators=(",", ":")),
            ),
        )


def recent(path: Path, limit: int):
    if not 1 <= limit <= 1000:
        raise ReviewError("History limit must be 1..1000.")
    if not path.is_file():
        raise ReviewError(f"No history at {path}. Run a scan with --save-history PATH.")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.row_factory = sqlite3.Row
        result = []
        for row in db.execute("SELECT * FROM reviews ORDER BY id DESC LIMIT ?", (limit,)):
            data = dict(row)
            data["metrics"] = json.loads(data["metrics"])
            result.append(data)
        return result
