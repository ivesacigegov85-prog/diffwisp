# Integrate with a repository

## GitHub pull requests

This repository exposes a [composite action](../action.yml). The action reads already checked-out Git objects, compares the common ancestor to the PR head and appends a compact review to the GitHub job summary.

Save this example as `.github/workflows/review.yml` in a repository you maintain. These examples pin the action and hook to a [tested commit](https://github.com/ivesacigegov85-prog/diffwisp/actions/runs/53131945175). Review changes before updating to a different SHA. Do not execute a copy supplied by a pull request.

```yaml
name: Review changes
on: pull_request
permissions:
  contents: read
jobs:
  diffwisp:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          fetch-depth: 0
          persist-credentials: false
      - name: Review the PR
        id: review
        uses: ivesacigegov85-prog/diffwisp@56c8afe75aec91e25f90a1c7d054d77247ab1689
        with:
          fail-on: never
```

The action uses Python 3.12 and installs the three locked runtime wheels in a fresh directory on the runner. Setup can require network access. Scanning itself uses local Git objects. The action never posts a review, sends code to a hosted model or uploads an artifact. Treat the job summary as visible to people who can read the run.

| Input | Default | Effect |
| --- | --- | --- |
| `base` | PR base SHA | Required outside a PR. Supply a real commit or locally resolvable ref. |
| `head` | PR head SHA or HEAD | Commit to compare against the merge base. |
| `fail-on` | `never` | `confirmed`, `error`, `warning` or `info` from the [gate table](scoring.md#choose-a-gate). |
| `min-score` | unset | Fails if the after score is unavailable or below this threshold. |
| `include-source` | `false` | Set the string `"true"` only if local runner exports may contain code. |

The outputs are `report-path` (a directory on that runner), `introduced` (new finding count) and `score` (blank when unassessed). Gates evaluate after report generation. The summary includes at most twelve new items. For unchanged findings, score deductions, removed-line evidence and all metrics use the JSON or full Markdown report.

If a history boundary prevents a comparison, use a full checkout with both the target and head commits available. A pull request can differ from GitHub's synthetic merge commit. The action uses the event's two SHAs rather than scoring unrelated changes introduced by that merge.

## CLI on other CI systems

Install Diffwisp into a trusted environment. Invoke its installed entry point from a directory outside the untrusted checkout. A CI administrator can supply a policy from a trusted path.

```sh
python -I -m diffwisp scan /workspace/project \
  --base "$BASE_SHA" --head "$HEAD_SHA" --merge-base \
  --config /opt/review/policy.toml --no-source \
  --out-dir /tmp/diffwisp-reports --fail-on error
```

On GitHub, `summary.md` can be appended to `$GITHUB_STEP_SUMMARY`. SARIF 2.1.0 contains current findings. `baselineState` distinguishes new and unchanged results. Deleted code uses `properties.previousLocation` and a message with the old path. Coverage has no source location. Some code-scanning consumers display only results with current physical locations. Use the Markdown or HTML review for the complete picture.

## Pre-commit

The included [hook](../.pre-commit-hooks.yaml) reviews the full index and gates newly confirmed observations. Use a reviewed immutable commit for `rev` in your `.pre-commit-config.yaml`.

```yaml
repos:
  - repo: https://github.com/ivesacigegov85-prog/diffwisp
    rev: 56c8afe75aec91e25f90a1c7d054d77247ab1689
    hooks:
      - id: diffwisp
```

For an advisory local check run `diffwisp --staged`. A confirmed TODO is still a confirmed finding. If that is too strict, choose a trusted policy or a severity gate instead.

[Security boundaries](../SECURITY.md) · [Detailed usage](usage.md)
