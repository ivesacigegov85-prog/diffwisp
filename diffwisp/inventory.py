"""Optional, explicit package inventories. Only directory entries are read."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .model import ReviewError


def _entries(directory):
    try:
        return list(directory.iterdir())
    except OSError as exc:
        raise ReviewError(f"Cannot list package directory {directory}: {exc}") from exc


def _python_modules(directory):
    names = set()
    for child in _entries(directory):
        name = child.name
        if child.is_dir() and name.isidentifier():
            names.add(name)
        elif child.suffix in {".so", ".pyd", ".py", ".pyc"}:
            names.add(name.split(".")[0])
    return frozenset(names)


def _node_modules(directory):
    names = set()
    for child in _entries(directory):
        if child.name.startswith("@") and child.is_dir() and not child.is_symlink():
            names.update(f"{child.name}/{p.name}" for p in _entries(child) if p.is_dir())
        elif not child.name.startswith(".") and child.is_dir():
            names.add(child.name)
    return frozenset(names)


@dataclass(frozen=True)
class Inventory:
    python: frozenset[str] | None = None
    node: frozenset[str] | None = None

    @classmethod
    def load(cls, site: Path | None = None, modules: Path | None = None):
        return cls(
            _python_modules(site) if site else None, _node_modules(modules) if modules else None
        )

    def missing(self, ecosystem, name):
        names = self.python if ecosystem == "py" else self.node
        return names is not None and name not in names

    def summary(self):
        return {
            key: len(names)
            for key, names in (("python", self.python), ("node", self.node))
            if names is not None
        }
