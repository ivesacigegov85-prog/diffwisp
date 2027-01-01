# Diffwisp

[![CI](https://github.com/ivesacigegov85-prog/diffwisp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ivesacigegov85-prog/diffwisp/actions/workflows/ci.yml)　Python 3.11+ · Git 2.36+ · [MIT](LICENSE)

**Review the last edit your coding assistant made, before you commit it.**

Diffwisp compares two Git snapshots on your machine. It shows what changed, which observations are new, and what still needs a human check. Copy a repair prompt for Codex, Claude Code, Cursor or Gemini CLI. No model account, API key or background service is required.

[简体中文](README.zh-CN.md) · [Example review](examples/review.md) · [Rule catalog](docs/rules.md) · [Scoring](docs/scoring.md) · [GitHub Actions](docs/automation.md) · [Plugins](docs/plugins.md)

![Diffwisp example showing a lost retry, the exact two-sided diff and a confidence-qualified method lookup](docs/review.svg)

## Run in a minute

On Windows x64 a [portable folder](docs/windows.md) can also be built from source. Its two launchers open the demo or a repository picker. No separate Python installation is needed to run that folder.

For the CLI, use Python 3.11+ and Git 2.36+. Install in a virtual environment, then try the synthetic checkout example anywhere.

```sh
python -m pip install "git+https://github.com/ivesacigegov85-prog/diffwisp.git"
diffwisp demo --open
```

In the repository you are working on, run one command after an agent edit.

```sh
diffwisp --open
```

The report opens in your browser in English. Switch to Simplified Chinese in the header or start with `--lang zh`. Select a finding to see its location, evidence, suggested change and acceptance criteria. **Copy fix prompt** includes only newly confirmed observations. Paste it into the assistant you already use. Re-run the same comparison after the fix.

Prefer a repeatable local workspace? `diffwisp serve --open` starts a loopback-only view with a **Rescan** button. Stop it with Ctrl+C. The [standalone HTML example](examples/review.html) can also be downloaded and opened offline.

### Already have uncommitted work?

Capture your current edits before the assistant starts. Only the differences since that baseline enter the next review. Existing findings within a file the assistant also touches are paired separately.

```sh
diffwisp snapshot
# Let the assistant edit the project.
diffwisp --since before --open
```

This opt-in command stores uncommitted text alongside a reference to HEAD in the worktree's private Git directory. It leaves the index and branch alone. Treat the snapshot as private source and remove it with `diffwisp snapshot --delete` when finished. [Snapshot storage and limits](docs/usage.md#separate-one-round-of-edits).

## Choose what to compare

| Command | Scope |
| --- | --- |
| `diffwisp` | HEAD to the working tree, including staged, unstaged and non-ignored untracked source |
| `diffwisp --since before` | Saved local snapshot to working tree, even across commits |
| `diffwisp --staged` | HEAD to the index, ignoring later working-tree edits |
| `diffwisp --commit HEAD` | First parent to commit, including an initial commit |
| `diffwisp --base main --head feature` | Compare the two branch tips without switching branches |
| `diffwisp --base origin/main --merge-base` | Review this branch since divergence from its target |
| `diffwisp --pr 42 --base origin/main --fetch-pr` | Explicitly fetch one GitHub PR head from origin and compare it to the merge base |
| `diffwisp --pr 42 --base main --head pr/42` | Review already fetched objects offline |
| `diffwisp scan ../some-project --out-dir diffwisp-reports` | Write all reports for a separate checkout |

Use the actual PR target and up-to-date refs. The scanner never fetches a PR implicitly. [More CLI options and offline installation](docs/usage.md).

## What it catches

- **Python** uses the interpreter's AST and symbol tables. **JavaScript, JSX, TypeScript and TSX** use Tree-sitter. The engine never imports the target application or runs its tests.
- **29 rules** cover unresolved imports, missing methods, placeholders, suspicious success returns, copied functions, lost error handling, removed tests, conflicting settings, stale API examples and more. Other languages still get a file diff and can use a [custom adapter](examples/plugin.py).
- **Two-sided evidence** keeps original coordinates for deleted code. Existing findings survive line shifts and Git-detected renames. A parse failure can make an old finding unverifiable.
- **Optional local inventory** checks a specified Python `site-packages` or Node `node_modules` directory. A missing declaration alone never proves a package does not exist.
- **Transparent scoring** records every deduction and its cap. The six default weights are 30 correctness, 20 maintainability, 20 reliability, 15 tests, 10 performance and 5 documentation. Missing dimensions show as unassessed. Compare scores only when their scopes match.

### Measure the change

```sh
diffwisp --base main --head HEAD --merge-base \
  --coverage-before /tmp/base.json --coverage-after /tmp/head.json \
  --config /path/to/trusted-policy.toml --out-dir diffwisp-reports
```

Bring comparable coverage.py JSON, Istanbul summary JSON, LCOV or Cobertura reports. Without them, line coverage stays **unassessed**. The tool separately compares test counts, structural complexity and direct dependency counts. The [example policy](examples/policy.toml) documents the defaults.

### Export or gate

```sh
diffwisp --format prompt -o diffwisp-reports/fix.md
diffwisp --format github --no-source
diffwisp --staged --fail-on confirmed
diffwisp --out-dir diffwisp-reports --no-source --min-score 75
```

The output directory contains `report.html`, `report.md`, `report.json`, `report.sarif`, `summary.md` and `fix-prompt.md`. Exit codes are **0** for completion, **1** for a failed gate and **2** for a usage or review error. Default scans are advisory. The bundled [composite action](action.yml) writes to the GitHub job summary with read-only access. It does not post comments.

## Limits that affect interpretation

A confirmed observation describes a fact such as an empty exception handler. Intent remains a reviewer decision. Confidence values are rule-specific estimates. They are not calibrated probabilities. Static checks do not establish runtime correctness, actual latency, package-registry existence or behavioral equivalence. Unsupported, excluded, binary and oversized inputs are listed. See [scope and limitations](docs/rules.md).

HTML and JSON can include source code. Use `--no-source` for shared artifacts and inspect every export for sensitive metadata. Policies and Python plugins are loaded only when explicitly requested. See [security and privacy](SECURITY.md).

## Project

[Architecture](docs/architecture.md) · [Research and naming](COMPETITOR_ANALYSIS.md) · [Assistant workflow](docs/assistants.md) · [Contribution guide](CONTRIBUTING.md) · [Dependency audit](THIRD_PARTY.md) · [MIT](LICENSE)
