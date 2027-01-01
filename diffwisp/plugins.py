"""Explicit extension points. No discovery or loading from a reviewed repository."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

from .model import Analyzer, Checker, Reporter, ReviewError, Rule, digest
from .rules import builtin_rules

FORMATS = ("text", "json", "markdown", "html", "github", "sarif", "prompt")


class Registry:
    """Register one file analyzer per suffix, independent checks, and text reporters."""

    def __init__(self):
        self.rules = builtin_rules()
        self.checks: list[tuple[Rule, Checker, tuple[str, ...]]] = []
        self.languages: dict[str, Analyzer] = {}
        self.reporters: dict[str, Reporter] = {}
        self.loaded: list[str] = []

    def rule(self, rule: Rule, check: Checker | None = None, *, suffixes: tuple[str, ...] = ()):
        if rule.id in self.rules:
            raise ValueError(f"Duplicate rule {rule.id}")
        self.rules[rule.id] = rule
        if check:
            self.checks.append((rule, check, suffixes))

    def language(self, suffix: str, analyze: Analyzer):
        from .diff import SOURCE_EXT

        if (
            suffix in self.languages
            or suffix in SOURCE_EXT
            or not re.fullmatch(r"\.[a-z0-9_+-]+", suffix)
        ):
            raise ValueError(f"Duplicate or invalid language suffix {suffix!r}")
        self.languages[suffix] = analyze

    def reporter(self, name: str, render: Reporter):
        if (
            name in FORMATS
            or name in self.reporters
            or not re.fullmatch(r"[a-z][a-z0-9-]{1,35}", name)
        ):
            raise ValueError(f"Duplicate or invalid reporter {name!r}")
        self.reporters[name] = render

    def load(self, paths: list[Path]):
        for path in paths:
            file = path.resolve()
            if file.suffix != ".py" or not file.is_file():
                raise ReviewError(f"Trusted plugin must be an existing Python file: {file}")
            name = "_diffwisp_plugin_" + digest(str(file))
            try:
                spec = importlib.util.spec_from_file_location(name, file)
                module = importlib.util.module_from_spec(spec)
                sys.modules[name] = module
                spec.loader.exec_module(module)
                module.register(self)
                self.loaded.append(file.name)
            except Exception as exc:
                raise ReviewError(f"Plugin {path.name} failed to register: {exc}") from exc
        return self
