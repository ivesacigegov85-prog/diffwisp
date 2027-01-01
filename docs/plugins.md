# Extend Diffwisp

A plugin is a **trusted Python file** with one function, `register(api)`. It runs with the same permissions as the scanner. Never load a file from an untrusted change. No package discovery or per-repository autoload runs in the background.

Use the [complete example](../examples/plugin.py) to register a rule, a language and a report format.

```sh
diffwisp rules --plugin examples/plugin.py
diffwisp scan ../project --plugin examples/plugin.py --format locations
```

Paths for `--plugin` and `--config` resolve from the invoking directory. Repeat `--plugin` to compose trusted files. The registry loads plugins before validating the policy, so a policy can reference their IDs.

## Rule

```python
from diffwisp.model import Rule, Signal


def debug_print(source):
    for line, text in enumerate(source.text.split("\n"), 1):
        if text.lstrip().startswith("print("):
            yield Signal("TEAM101", line, "Possible diagnostic output.", "print", 0.6)


def register(api):
    api.rule(
        Rule(
            "TEAM101",
            "Check diagnostic output",
            "maintainability",
            "info",
            1,
            "Confirm the output is intended.",
            "The CLI output matches its documented contract.",
        ),
        debug_print,
        suffixes=(".py",),
    )
```

- `Source` contains a repository-relative `path`, UTF-8 `text`, a frozen set of all snapshot `paths` and `is_test`. Source is available to the plugin even with `--no-source`. The flag controls exported previews.
- The rule ID starts with an uppercase letter and has a project prefix followed by three digits. Use a unique prefix. `DW` belongs to the built-ins. Severity is `error`, `warning` or `info`. The category must match a [scoring dimension](../examples/policy.toml). Point costs are integers from 0 to 100.
- Yield `Signal(rule, line, evidence, key, confidence, confirmed=False)`. Line numbers start at 1. Use a semantic key that survives insertions above the finding. Avoid raw source, secrets or volatile line numbers. Repeated keys are paired one to one.
- Confidence is greater than 0 and at most 1. Reserve `confirmed=True` for a directly demonstrable fact. It requires confidence 1 and makes a newly introduced result eligible for the fix prompt. A line-based print match can occur in a string, so this example needs review.

## Language adapter

Register the metadata for each signal ID with `api.rule(rule)` and no checker. Then use `api.language(".note", analyze_notes)` with a new lowercase suffix. A built-in source adapter cannot be replaced.

```python
from diffwisp.model import Unit


def analyze_notes(source):
    unit = Unit("Notes", categories={"documentation"})
    for line, text in enumerate(source.text.split("\n"), 1):
        if text.strip() == "TBD":
            unit.emit("NOTE101", line, "A line contains only TBD.", "placeholder", confirmed=True)
    return unit
```

Return a fresh `Unit`. Mark only the categories you assessed. Set `valid=False` on an unreadable grammar to avoid false resolutions. Leave unmeasured complexity as `None`. For structural comparisons, provide `Function` entries and normalized signatures. Read the [public data types](../diffwisp/model.py) for supported fields.

## Reporter

```python
def locations(report):
    return "".join(f"{f.path}:{f.line} [{f.rule}] {f.title}\n" for f in report.introduced())


def register(api):
    api.reporter("locations", locations)
```

Reporters return a string. Choose a distinct lowercase name of 2–36 letters, digits or hyphens starting with a letter. Select it with `--format locations`. `--out-dir` always writes the standard six files. A reporter should leave the report unchanged and escape untrusted text for its output medium.

For testing, call `review(Comparison.memory("fixture", before, after), registry=registry)` with dictionaries of path-to-text pairs. Include tests for a new signal, a shifted existing signal, an intentional exception and a resolution. See [the integration tests](../tests/test_cli.py).
