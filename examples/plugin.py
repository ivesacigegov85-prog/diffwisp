"""An explicitly loaded extension demonstrating all three public extension points."""

from diffwisp.model import Rule, Signal, Unit


def debug_print(source):
    for line, text in enumerate(source.text.split("\n"), 1):
        if text.lstrip().startswith("print("):
            yield Signal(
                "TEAM101", line, "A print statement may be diagnostic output.", "print", 0.6
            )


def analyze_notes(source):
    unit = Unit("Notes", categories={"documentation"})
    for line, text in enumerate(source.text.split("\n"), 1):
        if text.strip() == "TBD":
            unit.emit(
                "NOTE101", line, "A line consists only of TBD.", "placeholder", confirmed=True
            )
    return unit


def locations(report):
    return "".join(f"{f.path}:{f.line} [{f.rule}] {f.title}\n" for f in report.introduced())


def register(api):
    api.rule(
        Rule(
            "TEAM101",
            "Check diagnostic output",
            "maintainability",
            "info",
            1,
            "Confirm that this message belongs in user-visible output.",
            "The CLI output matches its documented contract.",
        ),
        debug_print,
        suffixes=(".py",),
    )
    api.rule(
        Rule(
            "NOTE101",
            "Unfinished release note",
            "documentation",
            "warning",
            1,
            "Describe the change in terms of user impact.",
            "No line in the release note contains only TBD.",
        )
    )
    api.language(".note", analyze_notes)
    api.reporter("locations", locations)
