"""Command-line interface. The default invocation reviews uncommitted changes."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tempfile
import webbrowser
from pathlib import Path

from . import __version__, snapshot
from .coverage import read_coverage
from .demo import demo
from .diff import clean
from .engine import review
from .git import Repository
from .history import recent, record
from .inventory import Inventory
from .model import SEVERITIES, ReviewError
from .plugins import FORMATS, Registry
from .policy import load_policy
from .render import render, value
from .server import serve

OUTPUTS = {
    "html": "report.html",
    "json": "report.json",
    "markdown": "report.md",
    "sarif": "report.sarif",
    "github": "summary.md",
    "prompt": "fix-prompt.md",
}


def _comparison(parser):
    parser.add_argument(
        "path", nargs="?", type=Path, default=Path("."), help="path inside the repository"
    )
    group = parser.add_argument_group(
        "comparison (default: HEAD vs working tree, including untracked files)"
    )
    group.add_argument(
        "--since", metavar="NAME", help="compare a saved local snapshot to the current worktree"
    )
    group.add_argument("--staged", action="store_true", help="review the index only")
    group.add_argument("--tracked-only", action="store_true", help="omit untracked files")
    group.add_argument("--commit", metavar="REV", help="compare a commit with its first parent")
    group.add_argument("--base", help="left revision, or PR target")
    group.add_argument("--head", help="right revision (defaults to HEAD for branch comparisons)")
    group.add_argument("--merge-base", action="store_true", help="review since the common ancestor")
    group.add_argument(
        "--pr", type=int, metavar="N", help="GitHub PR number, requires --base TARGET"
    )
    group.add_argument(
        "--fetch-pr", action="store_true", help="explicitly fetch PR head from origin"
    )
    parser.add_argument(
        "--python-site",
        type=Path,
        metavar="DIR",
        help="check imports against this site-packages directory",
    )
    parser.add_argument(
        "--node-modules",
        type=Path,
        metavar="DIR",
        help="check imports against this node_modules directory",
    )
    parser.add_argument("--coverage-before", type=Path, metavar="FILE")
    parser.add_argument("--coverage-after", type=Path, metavar="FILE")


def _analysis(parser):
    parser.add_argument("--config", type=Path, metavar="FILE", help="explicit trusted TOML policy")
    parser.add_argument(
        "--plugin",
        action="append",
        type=Path,
        default=[],
        metavar="FILE",
        help="execute a trusted Python extension (repeatable)",
    )
    parser.add_argument(
        "--no-source", action="store_true", help="omit source previews, retain evidence"
    )
    parser.add_argument(
        "--lang",
        choices=("en", "zh"),
        default="en",
        help="language of human-readable reports and fix prompts",
    )
    parser.add_argument(
        "--open", action="store_true", help="open the interactive report in your browser"
    )


def _output(parser):
    parser.add_argument("-f", "--format", default="text", metavar="FORMAT", help=", ".join(FORMATS))
    parser.add_argument(
        "-o", "--output", type=Path, metavar="FILE", help="write selected format to FILE"
    )
    parser.add_argument("--out-dir", type=Path, metavar="DIR", help="write all six export files")
    parser.add_argument(
        "--save-history", type=Path, metavar="DB", help="opt into local SQLite summary history"
    )
    parser.add_argument(
        "--fail-on",
        choices=("never", "confirmed", *SEVERITIES),
        default="never",
        help="gate new findings only. Severity thresholds include higher levels",
    )
    parser.add_argument(
        "--min-score", type=float, metavar="N", help="fail below N or if no score is available"
    )
    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="fail if there are scan warnings or unverified observations",
    )


def parser():
    root = argparse.ArgumentParser(
        prog="diffwisp",
        description="Local change review for AI-assisted code.",
        epilog="Run diffwisp with no arguments for a working-tree review. Try diffwisp demo --open.",
    )
    root.add_argument("--version", action="version", version=f"diffwisp {__version__}")
    commands = root.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("scan", help="inspect Git changes locally")
    _comparison(scan)
    _analysis(scan)
    _output(scan)
    saved = commands.add_parser(
        "snapshot", help="capture uncommitted text under the private Git directory"
    )
    saved.add_argument("path", nargs="?", type=Path, default=Path("."))
    saved.add_argument("--name", default="before", help="checkout-local name (default: before)")
    saved.add_argument("--config", type=Path, metavar="FILE", help="trusted exclusions and limits")
    saved.add_argument(
        "--coverage", type=Path, metavar="FILE", help="save a measured baseline percentage"
    )
    manage = saved.add_mutually_exclusive_group()
    manage.add_argument("--replace", action="store_true", help="replace the named snapshot")
    manage.add_argument("--list", action="store_true", help="list snapshot names for this worktree")
    manage.add_argument("--delete", action="store_true", help="delete the named local snapshot")
    example = commands.add_parser("demo", help="try a built-in synthetic review, no Git required")
    _analysis(example)
    _output(example)
    live = commands.add_parser("serve", help="local rescan UI at a private loopback URL")
    _comparison(live)
    _analysis(live)
    live.add_argument("--port", type=int, default=0, help="default: select a free port")
    rules = commands.add_parser("rules", help="list rules and default point costs")
    rules.add_argument("--plugin", action="append", type=Path, default=[])
    history = commands.add_parser("history", help="read previously saved summaries")
    history.add_argument("database", type=Path)
    history.add_argument("--limit", default=20, type=int)
    history.add_argument("--json", action="store_true")
    return root


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.is_dir():
        raise ReviewError(f"Expected a regular output file at {path}.")
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".diffwisp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def _blocks(fresh, threshold):
    if threshold == "confirmed":
        return any(f.confirmed for f in fresh)
    if threshold in SEVERITIES:
        rank = SEVERITIES.index(threshold)
        return any(SEVERITIES.index(f.severity) <= rank for f in fresh)
    return False


def _gate(args, report):
    if _blocks(report.introduced(), args.fail_on):
        return 1
    score = report.scores["after"]["total"]
    if args.min_score is not None and (score is None or score < args.min_score):
        return 1
    if args.require_complete and (
        report.warnings or any(f.status == "unverified" for f in report.findings)
    ):
        return 1
    return 0


def _publish(args, report, registry):
    def export(kind):
        return render(report, kind, registry, language=args.lang)

    html_path = None
    if args.out_dir:
        for kind, name in OUTPUTS.items():
            _write(args.out_dir / name, export(kind))
        html_path = args.out_dir / OUTPUTS["html"]
        print(f"Reports: {args.out_dir.resolve()}", file=sys.stderr)
    if args.output:
        _write(args.output, export(args.format))
        if args.format == "html":
            html_path = args.output
    elif not args.out_dir or args.format != "text":
        sys.stdout.write(export(args.format))
    if args.save_history:
        record(args.save_history, report)
    if args.open:
        if not html_path:
            html_path = Path(tempfile.mkdtemp(prefix="diffwisp-")) / "report.html"
            _write(html_path, export("html"))
        print(f"Report: {html_path.resolve()}", file=sys.stderr)
        webbrowser.open(html_path.resolve().as_uri())
    return _gate(args, report)


def _history(args):
    rows = recent(args.database, args.limit)
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        for row in rows:
            print(
                clean(
                    f"{row['recorded_at']} UTC · {row['repository']} · "
                    f"{value(row['score_before'])} → {value(row['score_after'])} · "
                    f"{row['new_findings']} new / {row['resolved']} resolved"
                )
            )
    return 0


def _snapshot(args):
    with Repository(args.path) as repo:
        if args.list:
            for name in snapshot.names(repo):
                print(name)
            return 0
        if args.delete:
            snapshot.forget(repo, args.name)
            print(f"Deleted local snapshot {args.name}.")
            return 0
        policy = load_policy(args.config, Registry().rules)
        saved = snapshot.save(
            repo, args.name, policy, coverage=read_coverage(args.coverage), replace=args.replace
        )
    print(f"Saved {saved['name']} · {len(saved['overlay'])} path(s) in the local Git directory.")
    print("Snapshot may contain source. Keep it private and remove it when finished.")
    if saved["skipped"]:
        print(
            f"{len(saved['skipped'])} path(s) omitted. Their contents cannot be compared.",
            file=sys.stderr,
        )
    print(f"Review with diffwisp --since {args.name} --open")
    return 0


def _comparison_input(args, repo, policy):
    if args.since is not None:
        modes = (
            args.commit,
            args.staged,
            args.base,
            args.head,
            args.pr is not None,
            args.fetch_pr,
            args.merge_base,
            args.tracked_only,
        )
        if any(modes):
            raise ReviewError(
                "--since compares a saved snapshot to the working tree. Choose one comparison mode."
            )
        return snapshot.compare(repo, args.since, policy)
    return repo.compare(
        commit=args.commit,
        staged=args.staged,
        base=args.base,
        head=args.head,
        pr=args.pr,
        fetch_pr=args.fetch_pr,
        merge_base=args.merge_base,
        tracked_only=args.tracked_only,
    ), None


def _validate_output(args, registry):
    if args.min_score is not None and not 0 <= args.min_score <= 100:
        raise ReviewError("Use --min-score between 0 and 100.")
    if args.format not in FORMATS and args.format not in registry.reporters:
        raise ReviewError(f"Unknown format: {args.format}")


def _perform(args):
    if args.command == "snapshot":
        return _snapshot(args)
    if args.command == "history":
        return _history(args)
    registry = Registry().load(args.plugin)
    if args.command == "rules":
        for rule in registry.rules.values():
            print(
                f"{rule.id:<9} {rule.category:<17} {rule.severity:<8} {rule.cost:2}  {rule.title}"
            )
        return 0
    policy = load_policy(args.config, registry.rules, args.no_source)
    if args.command != "serve":
        _validate_output(args, registry)
    if args.command == "demo":
        return _publish(args, demo(policy=policy, registry=registry), registry)

    def scan():
        with Repository(args.path) as repo:
            comparison, baseline = _comparison_input(args, repo, policy)
            return review(
                comparison,
                policy=policy,
                registry=registry,
                inventory=Inventory.load(args.python_site, args.node_modules),
                coverage_before=read_coverage(args.coverage_before)
                if args.coverage_before
                else baseline,
                coverage_after=read_coverage(args.coverage_after),
            )

    if args.command == "serve":
        if args.fetch_pr:
            raise ReviewError("Fetch once with scan --fetch-pr before serving a local PR review.")
        with Repository(args.path):
            pass
        serve(scan, port=args.port, language=args.lang, launch=args.open)
        return 0
    return _publish(args, scan(), registry)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in {
        "scan",
        "snapshot",
        "rules",
        "history",
        "demo",
        "serve",
        "-h",
        "--help",
        "--version",
    }:
        argv.insert(0, "scan")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    try:
        return _perform(args)
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return 0
    except (ReviewError, OSError, UnicodeError, sqlite3.Error) as exc:
        print(f"diffwisp: {clean(str(exc))}", file=sys.stderr)
        return 2
