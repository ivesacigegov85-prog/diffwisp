"""Trusted composite action entry point. No imports or settings from the PR checkout."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def arguments(env, output):
    if not env.get("REVIEW_BASE"):
        raise ValueError("Provide the base input outside pull_request events.")
    argv = [
        "scan",
        env["GITHUB_WORKSPACE"],
        "--out-dir",
        str(output),
        "--base",
        env["REVIEW_BASE"],
        "--head",
        env.get("REVIEW_HEAD") or "HEAD",
        "--merge-base",
        "--fail-on",
        env.get("REVIEW_FAIL_ON") or "never",
    ]
    if env.get("REVIEW_PR"):
        argv.extend(["--pr", env["REVIEW_PR"]])
    if env.get("REVIEW_MIN_SCORE"):
        argv.extend(["--min-score", env["REVIEW_MIN_SCORE"]])
    if env.get("REVIEW_INCLUDE_SOURCE") != "true":
        argv.append("--no-source")
    return argv


def publish(env, output):
    with Path(env["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf8") as summary:
        summary.write((output / "summary.md").read_text(encoding="utf8"))
    report = json.loads((output / "report.json").read_bytes())
    total = report["scores"]["after"]["total"]
    count = sum(issue["status"] == "new" for issue in report["findings"])
    with Path(env["GITHUB_OUTPUT"]).open("a", encoding="utf8") as out:
        print(f"report-path={output}", file=out)
        print(f"score={total if total is not None else ''}", file=out)
        print(f"introduced={count}", file=out)


def main():
    env = os.environ
    scratch = Path(tempfile.mkdtemp(dir=env["RUNNER_TEMP"], prefix="diffwisp-"))
    destination = scratch / "reports"
    try:
        argv = arguments(env, destination)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    # Keep the scanner isolated from both target modules and editable installs.
    packages = scratch / "packages"
    try:
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--quiet",
                "--only-binary=:all:",
                "--require-hashes",
                "--target",
                str(packages),
                "-r",
                str(ROOT / "requirements.lock"),
            ],
            cwd=scratch,
            check=True,
        )
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"Could not install the locked parser wheels: {exc}", file=sys.stderr)
        return 2
    sys.path[:0] = [str(ROOT), str(packages)]
    from diffwisp.cli import main as run

    status = run(argv)
    if status in (0, 1):
        publish(env, destination)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
