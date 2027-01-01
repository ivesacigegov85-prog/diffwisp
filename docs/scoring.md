# How a score is calculated

[Rule catalog](rules.md) · [Example report](../examples/review.md) · [Implementation](../diffwisp/score.py)

Diffwisp measures the assessed part of a change. A high score cannot certify a repository or replace its tests.

| Dimension | Default points | Evidence that can activate it |
| --- | ---: | --- |
| Correctness | 30 | Parsing, local symbols, imports and behavior changes |
| Maintainability | 20 | Parsed function bodies, bindings, comments and structural complexity |
| Reliability | 20 | Parsed source, recognized configuration or changed error handling |
| Test integrity | 15 | Recognized test files, test changes or supplied line coverage |
| Performance | 10 | Parsed source with structural iteration and blocking-call checks |
| Documentation | 5 | Comparable routes or Python function documentation |

A positive-weight dimension becomes **assessed** when an applicable check ran or a finding exists in it. A dimension with no supporting input is **unassessed** and has `earned: null`. A zero-weight dimension is **disabled**. A score can be unavailable on either side. An assessed performance dimension represents structural checks only.

## Calculation

1. Analyze each complete, readable changed file on both sides. Pair observations by rule, rename-aware path and a rule-specific semantic key. Match repeated occurrences one to one in source order. A line shift alone does not introduce a new issue.
2. Keep existing observations on changed files in both scores. Include findings in unchanged context when the change introduces or removes them. Add transition risks, such as a deleted test, to the after score even when the evidence is on a deleted line.
3. For each active dimension start with its weight. The raw loss is `round_half_up(rule cost × confidence, 2)`. Deduct the smaller of that loss and the remaining dimension points. Additional losses in a depleted dimension are recorded at zero. Severity controls ordering and gates. It does not multiply the cost.
4. Sum earned points and divide by the sum of assessed weights. Multiply by 100 and round half up to two decimal places. With no assessed weight the total is `null`. With unequal dimension statuses or incomplete parsing the normalized score delta is `null`. Review scope warnings independently.

Deductions are allocated in a deterministic order by status, severity, confirmation, confidence, path, line and rule. A single edit may trigger several independently inspectable signals. For example, replacing a working function with a constant success can incur both a correctness and a reliability loss.

### Reproduce the synthetic checkout

Run `diffwisp demo --format markdown`. The before score is 99 because one TODO costs a point. That TODO disappears and another is introduced elsewhere. All 100 points are assessed on both sides.

| After observation | Calculation | Loss |
| --- | --- | ---: |
| DW104 · missing visible method | 12 × .93 | 11.16 |
| DW204 · new TODO | 1 × 1 | 1 |
| DW302 · empty exception handler | 9 × 1 | 9 |
| DW401 · test removed | 7 × .94 | 6.58 |
| DW404 · measured coverage decline | 5 × .90 | 4.50 |
| DW601 · documented route | 3 × .72 | 2.16 |
| **Total loss** | | **34.40** |

The after score is **65.60**, a change of **−33.40**. Only DW204 and DW302 enter the fix prompt. A confidence percentage is a chosen heuristic, without statistical calibration. Review candidates affect the score but require human judgment.

In a source-only edit with 80 assessed points and a single 10.32-point loss, the result is `(80 − 10.32) / 80 × 100 = 87.10`. The absent tests and documentation receive no score. The scorecard and JSON preserve the denominator.

## Compare measurements

- **Branch complexity** sums functions and branch decisions in changed sources. Python counts conditional statements and expressions, loops, handlers, match cases, comprehensions and extra boolean operands. JS/TS counts branches, loops, cases, handlers and short-circuit operators. Function-level DW206 counts a base point and decisions within its own body. This is a repeatable structural measure, with language-specific approximations.
- **Tests** counts recognized test definitions or calls in changed source. **Line coverage** comes only from supplied reports. Its delta is in percentage points.
- **Dependencies** counts distinct direct names per ecosystem across scanned manifests, including recognized development and optional dependencies. The JSON lists added and removed names. Version-only changes do not increase this count. Missing, unreadable or truncated manifest inventories can make the comparison unavailable.

## Configure a policy

Create a trusted TOML file outside an untrusted checkout, then pass `--config path/to/review.toml`. Unspecified keys retain their defaults. Weight overrides are merged first and the six resulting integers must sum to 100. Penalties are integers from 0 to 100. A cost of zero leaves a finding visible. Disabling the rule suppresses it.

```toml
complexity = 15
churn = 120
disabled = ["DW501"]
exclude = ["generated/*", "*/migrations/*"]
include_source = false

[weights]
tests = 20
maintainability = 15

[penalties]
DW204 = 0
DW302 = 12
```

See the [full example](../examples/policy.toml) for resource controls. `--no-source` always wins over the policy file.

## Choose a gate

| Option | Exit 1 when |
| --- | --- |
| `--fail-on confirmed` | Any new confirmed observation, even an informational marker |
| `--fail-on error` | Any new error, including high-severity review candidates |
| `--fail-on warning` | Any new warning or error |
| `--fail-on info` | Any new observation |
| `--min-score 75` | After score below 75 or unassessed |
| `--require-complete` | Scan warnings or unverified observations |

The default is advisory (`--fail-on never`). Combine gates to fail when **any** selected condition is met. Reports are written before the gate is evaluated. Usage, invalid policy, missing input and execution errors return 2. A zero weighted penalty does not silence a severity gate.
