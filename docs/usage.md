# Using Diffwisp

[Overview](../README.md) · [简体中文](../README.zh-CN.md) · [Rules](rules.md) · [Scoring](scoring.md)

## Install

Use Git 2.36+ and Python 3.11+ with a wheel available for each of the [three runtime packages](../requirements.lock). For a reproducible setup, check out a reviewed commit. On macOS or Linux, create a virtual environment with `python3 -m venv .venv` and activate it with `. .venv/bin/activate`. On Windows PowerShell use `py -m venv .venv` and `.venv\Scripts\Activate.ps1`. You can also invoke the environment's full executable path.

```sh
git clone https://github.com/ivesacigegov85-prog/diffwisp.git
cd diffwisp
python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
python -m pip install --no-deps .
python tools/verify_licenses.py
python -m pip check
diffwisp demo --open
```

The scanner and report viewer work offline after installation. The source checkout includes the compiled viewer. Building an ordinary Python wheel does not require Node.

### Bring a wheelhouse to a disconnected machine

On a connected machine with the same OS, CPU architecture and Python version, run these commands inside the checkout.

```sh
python -m pip download --only-binary=:all: --require-hashes -r requirements.lock -d wheels
python -m pip wheel --no-deps . -w wheels
```

Transfer `wheels/`, `requirements.lock` and the project notices. Verify the locally built Diffwisp wheel against a separately retained checksum. In the disconnected virtual environment run the following.

```sh
python -m pip install --no-index --find-links wheels --require-hashes -r requirements.lock
python -m pip install --no-index --find-links wheels --no-deps diffwisp==0.1.0
python -m pip check
diffwisp --version
diffwisp demo --lang zh --open
```

## Choose a baseline

All scans read from the root of the containing repository. A supplied path identifies a checkout, even when it points to a subdirectory. Paths printed in reports are relative to that root.

| Purpose | Example | Baseline and result |
| --- | --- | --- |
| Agent just finished | `diffwisp --open` | HEAD → current working tree, including staged edits and non-ignored untracked source |
| Exclude untracked | `diffwisp --tracked-only` | HEAD → working tree, tracked paths only |
| Before committing | `diffwisp --staged` | HEAD → Git index |
| Audit one commit | `diffwisp --commit abc1234` | First parent → specified commit |
| Compare releases | `diffwisp --base v1 --head v2` | Exact left → right commit |
| Review a topic branch | `diffwisp --base main --merge-base` | Merge base with main → HEAD |
| Review another checkout | `diffwisp scan ../project --commit HEAD` | First parent → HEAD there |
| Already have a PR head | `diffwisp --pr 41 --base origin/main --head abc1234` | Merge base with target → specified head |
| Fetch one GitHub PR | `diffwisp --pr 41 --base origin/main --fetch-pr` | Explicit network request to origin, then merge-base comparison |

An initial commit and an unborn HEAD have an empty baseline. For a shallow clone fetch enough history to resolve both commits and their common ancestor. A missing parent is reported as an error. A commit comparison never includes unrelated working tree edits. Git detects tracked renames at 50% similarity. A new untracked destination may appear as a deletion and an addition.

PR mode requires its actual target. Refresh the target separately if necessary. With no `--head`, the scanner tries `refs/remotes/origin/pr/N`, `refs/pull/N/head`, `refs/remotes/pull/N/head` and `refs/heads/pr/N`. Only `--fetch-pr` requests network access. That command updates `refs/remotes/origin/pr/N` and Git fetch metadata. It does not change the active branch. A local head and a PR number are a user-supplied pairing.

## Separate one round of edits

A working tree may already include human edits. Capture those changes before handing the task to an assistant. The default snapshot name is `before`.

```sh
diffwisp snapshot
diffwisp --since before --open
diffwisp serve --since before --open
diffwisp snapshot --list
diffwisp snapshot --delete
```

Use a distinct name for each task. To retain a measured line coverage baseline as well, pass `--coverage` when saving.

```sh
diffwisp snapshot --name checkout --coverage /tmp/initial.json
diffwisp --since checkout --coverage-after /tmp/final.json --out-dir diffwisp-reports
diffwisp snapshot --name checkout --delete
```

A snapshot is tied to one Git worktree. A capture records the current HEAD and the uncommitted, non-ignored text overlay, including staged and untracked edits as they appear on disk. It also records paths of deletions and unreadable inputs. Unchanged committed code stays in Git. The command does not create a commit, stage files, reset, stash or switch branches. Later commits can be included as long as Git still has the original base. This measures edits between two points in time, regardless of who made them.

Data lives under `$(git rev-parse --absolute-git-dir)/diffwisp/snapshot-NAME.json` as **plain text**, without preview redaction. Keep it private. Name snapshots with up to 48 ASCII letters, digits, underscores or dashes. A duplicate name requires `--replace` or a different name. Delete the specific named snapshot after review. A snapshot contains source and may not be suitable on a shared machine. It is not a backup.

Built-in sensitive and generated paths, policy exclusions, binary data, symlinks and oversized files are omitted and reported. Pass the same trusted `--config` at capture and review. Capture refuses an excessive uncommitted overlay instead of silently recording only part. Source totals are limited to 24 MB and the encoded file to 64 MB. `--no-source` governs reports only. Coverage input supplied with `--coverage-before` at review time overrides any stored percentage.

## Work locally

```sh
diffwisp serve --lang zh --open
diffwisp --staged --out-dir diffwisp-reports
diffwisp --format prompt -o diffwisp-reports/fix.md
diffwisp --save-history .diffwisp/history.sqlite
diffwisp history .diffwisp/history.sqlite --limit 10 --json
```

`--open` writes a standalone HTML file, using a private temporary directory unless an HTML destination is given. The path is printed to stderr. Remove saved reports when done. `serve` binds only to `127.0.0.1`. Keep the printed URL private. **Rescan** rereads the selected local comparison. Stop the server with Ctrl+C. Fetch a PR once before serving it.

In the HTML viewer, use **/** to search, **j** and **k** to move through findings, and **Esc** to close the export menu. Expand each dimension on **Scorecard** to audit deductions. **Changes** keeps old and new line numbers. A finding in an unchanged caller may have a location without a diff hunk.

`--lang zh` selects Simplified Chinese for built-in findings, fix prompts and human-readable reports. English is the default. The HTML language switch also changes clipboard text and Markdown exports. Git diagnostics, some scope messages, parser errors and plugin text can remain in their original language. JSON and SARIF keep stable keys.

History is opt-in. SQLite stores a timestamp, repository name, comparison labels, counts, numeric metrics, score and version. It omits source and individual findings. Use a separate file per project if names could overlap. `history` reads up to 1,000 summaries, most recent first.

## Add evidence

```sh
diffwisp --python-site /path/to/lib/python3.12/site-packages --node-modules ./node_modules
diffwisp --base main --head HEAD --merge-base --coverage-before base.json --coverage-after head.json
```

Inventories use top-level directory names and filenames only. The same inventory is applied to both snapshots. Use a directory from the target environment. Editable installs, namespace packages, custom loaders, bundled code, and workspace links can make directory checks inconclusive.

Coverage input accepts UTF-8 coverage.py JSON (`totals.covered_lines` / `num_statements`), Istanbul summary JSON (`total.lines`), LCOV (`SF` and `DA`), and Cobertura XML root line counts or `line-rate`. Each report is limited to 32 MB. DTDs and XML entities are rejected. Missing or empty measurements remain unassessed. Match instrumentation, test selection, include/exclude rules and revision before comparing. The scanner does not run test commands.

## Output and policy

| Format | `--out-dir DIR` | Contents |
| --- | --- | --- |
| `text` | stdout by default | Compact local triage |
| `html` | `report.html` | Standalone interactive review |
| `markdown` | `report.md` | All statuses, change list, scorecard and prompt |
| `json` | `report.json` | [Versioned report](report.schema.json), metrics, policy and optional hunks |
| `sarif` | `report.sarif` | SARIF 2.1.0 for new and existing observations |
| `github` | `summary.md` | Metrics and up to twelve new observations, under 60 KB |
| `prompt` | `fix-prompt.md` | New, confirmed observations only |

Use `-f FORMAT -o FILE` for a single export. Files are replaced atomically. Use a private output directory. Add `diffwisp-reports/` and `.diffwisp/` to the target's ignore file to avoid committing reports. A custom report name inside the project can become input to a later scan.

Start with [examples/policy.toml](../examples/policy.toml) and pass it with `--config`. Policies are never automatically loaded. `--no-source` overrides `include_source`. The exclusion patterns are case-sensitive shell globs against the full repository-relative path, using forward slashes. A `*` can match a slash. See the [scoring guide](scoring.md) for gates and the [plugin guide](plugins.md) for `--plugin`.

Run `diffwisp scan --help` for flags and `diffwisp rules` for installed rules. If a scan returns no score, inspect the file list and assessed weight before adjusting limits.
