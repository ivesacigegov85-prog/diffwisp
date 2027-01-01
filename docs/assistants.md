# Review one round of AI edits

Use the same workflow with Codex, Claude Code, Cursor or Gemini CLI. No assistant-specific extension or service is required.

1. Start with a known baseline. If the worktree already includes edits, run `diffwisp snapshot` before the assistant starts. This stores uncommitted text privately under Git metadata. Use `--since before` in the following scans. Diffwisp compares points in time and cannot identify individual authors.
2. Give the assistant a task with explicit success and failure cases.
3. In the target repository, run `diffwisp --open`. For repeated edits, keep `diffwisp serve --open` running and use **Rescan** after each round.
4. Read the location and the evidence. Review removed tests, old-side lines and changes in callers even when the new source parses.
5. Use **Copy fix prompt** for the confirmed items, or **Copy this prompt** for one item. Review the text for sensitive identifiers and any embedded instructions before sharing.
6. Paste it into the current Codex task, Claude Code session, Cursor chat or Gemini CLI session. Keep the comparison baseline unchanged. Run the project's tests and compare the resulting diff again.

After finishing the review, remove the default local snapshot with `diffwisp snapshot --delete` if you created one. See [snapshot privacy and limits](usage.md#separate-one-round-of-edits).

## A concrete example

In `diffwisp demo --open` the checkout flow no longer schedules a retry after a timeout. An empty exception handler is directly visible at `src/checkout.py:14`. The checker can confirm the empty handler. Whether the product requires retries is a separate decision.

The same change calls `reserve_stock` on a local class without a visible definition. A runtime extension could supply that method. Diffwisp identifies the missing local member as a review candidate and leaves it out of the generated prompt. Inspect the actual receiver and ask for a behavioral test before changing an API.

A useful review request for the assistant is

> Reproduce a receipt timeout using the existing test harness. Check whether the checkout contract still requires a retry. Preserve unrelated edits and existing assertions. If a retry is required, add a failing regression test first, implement the smallest fix and show the test results. Explain remaining risks.

## Terminal handoff

```sh
diffwisp --staged --format prompt -o diffwisp-reports/fix.md
diffwisp --format prompt --lang zh
```

For a staged review, stage the fixes deliberately before rechecking with `--staged`. An uncommitted worktree scan compares everything against HEAD. Do not paste raw project data into an external assistant unless your project's data policy permits it.

[Detailed usage](usage.md) · [How confidence affects the score](scoring.md)
