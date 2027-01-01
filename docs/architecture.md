# Architecture

Diffwisp is a Python application with one in-memory report model shared by the terminal, an offline interactive viewer, a loopback rescan command and a GitHub composite action.

```text
Git objects / index / working tree        optional reports / inventories
                  │                                     │
           two path maps                                │
                  │                                     │
      bounded reads and diff hunks                      │
                  │                                     │
     language adapters + project facts ◀────────────────┘
                  │
        match signals across snapshots
                  │
        transition rules and scoring
                  │
                Report ──────▶ optional SQLite summaries
                  │
   text · JSON · Markdown · HTML · SARIF · PR summary · prompt
```

## Why these components

Python 3.11+ provides AST, the compiler's symbol table, TOML, virtual environments and SQLite. The CLI, CI adapter and rule extensions share one runtime. JavaScript and TypeScript need syntax-aware handling of JSX, TSX and language variants. Three pinned Tree-sitter wheels provide that support with no Node runtime in the installed scanner.

The review view is strict TypeScript compiled into a standalone HTML document with system fonts, original inline SVG icons and local CSS. Filtering, language selection, score inspection, copying and export are browser operations over the embedded report. This keeps installation and offline distribution small. React, a Tauri shell and a separate backend service are intentionally omitted. A live view reuses the same renderer and an optional loopback server.

## Pipeline

1. [git.py](../diffwisp/git.py) resolves revisions to commit IDs, enumerates paths with NUL-delimited Git output and reads blobs through a shared `cat-file --batch-command` process. Working tree bytes are read on demand. Avoid editing the checkout during a scan.
2. [diff.py](../diffwisp/diff.py) builds bounded, side-aware hunks. The line matcher works on normalized UTF-8 text. Display redaction is separate from the source passed to analyzers.
3. [engine.py](../diffwisp/engine.py) builds two sides. It prioritizes manifests, README documents and relevant source for cross-file evidence. It reuses unchanged built-in syntax facts when possible. Context checks are linked separately for each snapshot.
4. [python.py](../diffwisp/python.py), [javascript.py](../diffwisp/javascript.py) and [project.py](../diffwisp/project.py) produce units and typed signals. Evidence templates keep the same identifiers and measurements across languages. [inventory.py](../diffwisp/inventory.py) reads optional package directory entries. [coverage.py](../diffwisp/coverage.py) reads supplied measurement files.
5. [score.py](../diffwisp/score.py) pairs occurrences and computes transparent deductions. [transitions.py](../diffwisp/transitions.py) checks removals, assertion loss, new stubs, large mechanical rewrites and measured coverage decline. Deleted-line evidence can describe a newly introduced regression.
6. The [report model](../diffwisp/model.py) carries both coordinates, rule details, warnings, the effective policy and metrics. Renderers are deterministic for the same inputs, policy, toolchain and trusted plugins. See the [JSON schema](report.schema.json). Consumers should ignore unknown fields and reject unknown major schema versions.
7. [history.py](../diffwisp/history.py) stores only opt-in summaries in SQLite. The review remains usable without a database. [server.py](../diffwisp/server.py) handles fixed-scope requests with a per-run private URL.

## Optional working-tree baseline

[snapshot.py](../diffwisp/snapshot.py) stores a reference to the current Git commit and a bounded overlay of uncommitted text in worktree-local Git metadata. The overlay records tombstones for deletions. Restoring this in memory avoids mutating the index or creating a commit. A subsequent comparison discards unchanged paths and reuses the same two-sided analysis and report schema.

## What stays outside the process

A target's test execution, dependency installation, model inference, code edits and remote publication are deliberately separate. The optional PR fetch and trusted extension mechanism have explicit boundaries described in [SECURITY.md](../SECURITY.md). CI runs the installed package and checks that the generated JavaScript matches its TypeScript source.
