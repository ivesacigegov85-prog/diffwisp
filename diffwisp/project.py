"""Project context from text manifests and tree names. Never import target packages."""

from __future__ import annotations

import json
import posixpath
import re
import sys
import tomllib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import PurePosixPath

from .diff import CONFIG_EXT, DOC_EXT
from .inventory import Inventory
from .messages import msg
from .model import Source, Unit, digest
from .python import local_names

PY_DIST = {
    "pil": "pillow",
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "yaml": "pyyaml",
    "bs4": "beautifulsoup4",
    "dotenv": "python-dotenv",
    "jwt": "pyjwt",
    "dateutil": "python-dateutil",
    "attr": "attrs",
    "crypto": "pycryptodome",
    "fitz": "pymupdf",
    "serial": "pyserial",
}
MISSING_MODULE = object()
NODE_BUILTINS = {
    "assert",
    "async_hooks",
    "buffer",
    "child_process",
    "cluster",
    "console",
    "constants",
    "crypto",
    "dgram",
    "diagnostics_channel",
    "dns",
    "domain",
    "events",
    "fs",
    "http",
    "http2",
    "https",
    "module",
    "net",
    "os",
    "path",
    "perf_hooks",
    "process",
    "punycode",
    "querystring",
    "readline",
    "repl",
    "stream",
    "string_decoder",
    "sys",
    "test",
    "timers",
    "tls",
    "trace_events",
    "tty",
    "url",
    "util",
    "v8",
    "vm",
    "wasi",
    "worker_threads",
    "zlib",
    "inspector",
    "sqlite",
    "sea",
}
JS_EXT = (
    ".js",
    ".mjs",
    ".jsx",
    ".cjs",
    ".ts",
    ".tsx",
    ".d.ts",
    ".mts",
    ".cts",
    ".json",
    ".vue",
    ".svelte",
)
MANIFEST = re.compile(r"^(?:package\.json|pyproject\.toml|requirements(?:[-._]\w+)*\.txt)$", re.I)
DOC_ROUTE = re.compile(r"\b(GET|POST|PATCH|PUT|DELETE)\s+(/[\w./{}:<>-]*)")
CONFLICT = re.compile(r"(?m)^<{7,} .*$")
DEP_FIELDS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def project_file(path):
    p = PurePosixPath(path)
    return bool(
        MANIFEST.match(p.name)
        or p.name == "package-lock.json"
        or p.suffix.lower() in DOC_EXT | CONFIG_EXT
        or p.name.startswith(".env.")
    )


def _line(text, key):
    return next((i for i, s in enumerate(text.splitlines(), 1) if key in s), 1)


_COLON = re.compile(r"\s*:")
_JSON_TOKENS = re.compile(r'"(?:[^"\\]|\\.)*"|[{}]')


def _duplicate_keys(text, unit):
    # Called only on valid JSON with duplicate keys. One map per enclosing
    # object avoids attributing duplicate nested keys to an unrelated parent.
    groups = []
    start = 0
    for number, line in enumerate(text.split("\n"), 1):
        for token in _JSON_TOKENS.finditer(line):
            raw = token.group()
            if raw == "{":
                groups.append({})
            elif raw == "}":
                groups.pop()
            elif groups and _COLON.match(text, start + token.end()):
                key = json.loads(raw)
                group = groups[-1]
                if key in group:
                    unit.emit(
                        "DW305",
                        number,
                        msg("json_duplicate", group[key]),
                        digest(key),
                        confirmed=True,
                    )
                else:
                    group[key] = number
        start += len(line) + 1


def _number_offset(text, number):
    tokens = re.finditer(r'"(?:[^"\\]|\\.)*"|NaN|-?Infinity', text)
    return next((m.start() for m in tokens if m.group() == number), 0)


def _json(source, unit):
    duplicate = False

    def validate(pairs):
        nonlocal duplicate
        data = dict(pairs)
        duplicate |= len(data) != len(pairs)
        return data

    def invalid_number(token):
        raise json.JSONDecodeError(
            "Non-finite numbers are not valid JSON", source.text, _number_offset(source.text, token)
        )

    try:
        data = json.loads(source.text, object_pairs_hook=validate, parse_constant=invalid_number)
    except json.JSONDecodeError as exc:
        # Some conventions allow JSON comments. Do not label dialects as broken.
        if PurePosixPath(source.path).name not in {
            "tsconfig.json",
            "jsconfig.json",
            "settings.json",
            "launch.json",
            "tasks.json",
            "extensions.json",
        }:
            unit.emit("DW306", exc.lineno, msg("json_invalid", exc.msg), exc.msg, confirmed=True)
        unit.valid = False
        return {}
    except ValueError:
        unit.valid = False
        return {}
    if duplicate:
        _duplicate_keys(source.text, unit)
    return data if isinstance(data, dict) else {}


def _toml(source, unit):
    try:
        return tomllib.loads(source.text)
    except tomllib.TOMLDecodeError as exc:
        match = re.search(r"line (\d+)", str(exc))
        line = int(match[1]) if match else 1
        duplicate = "overwrite" in str(exc).lower() or "already" in str(exc).lower()
        unit.emit(
            "DW305" if duplicate else "DW306",
            line,
            msg("toml_duplicate") if duplicate else msg("toml_invalid"),
            "toml",
            confirmed=True,
        )
        unit.valid = False
        return {}


def _dict(obj):
    return obj if isinstance(obj, dict) else {}


def _pydeps(data):
    project = _dict(data.get("project"))
    groups = [_dict(project.get("optional-dependencies")), _dict(data.get("dependency-groups"))]
    for values in [project.get("dependencies"), *(g for group in groups for g in group.values())]:
        if isinstance(values, list):
            for value in values:
                if isinstance(value, str) and (match := re.match(r"\s*([\w.-]+)", value)):
                    yield normalize(match[1])
    poetry = _dict(_dict(data.get("tool")).get("poetry"))
    for section in [poetry, *_dict(poetry.get("group")).values()]:
        for name in _dict(_dict(section).get("dependencies")):
            if name != "python":
                yield normalize(name)


def _document(src):
    unit = Unit("Documentation")
    for number, text in enumerate(src.text.splitlines(), 1):
        for match in DOC_ROUTE.finditer(text):
            unit.routes[f"{match[1]} {match[2]}"] = number
    return unit


def _config(src, ext):
    unit = Unit("Configuration", categories={"reliability"})
    conflict = CONFLICT.search(src.text)
    if conflict and "=======" in src.text and ">>>>>>>" in src.text:
        unit.emit(
            "DW305",
            src.text.count("\n", 0, conflict.start()) + 1,
            msg("conflict"),
            "merge",
            confirmed=True,
        )
        unit.valid = False
    data = {}
    if unit.valid and ext in {".json", ".toml"}:
        data = _json(src, unit) if ext == ".json" else _toml(src, unit)
    return data, unit


def _settings(src, unit):
    seen = set()
    section = ""
    for number, text in enumerate(src.text.splitlines(), 1):
        if text.strip().startswith("["):
            section = text.strip()
        if match := re.match(r"\s*([\w.-]+)\s*=", text):
            key = (section, match[1])
            if key in seen:
                unit.emit(
                    "DW305",
                    number,
                    msg("duplicate_setting"),
                    ":".join(key),
                    0.9,
                )
            seen.add(key)


def _requirements(src, deps, unit):
    pins = {}
    for number, text in enumerate(src.text.split("\n"), 1):
        match = re.match(r"^\s*([a-zA-Z0-9][\w.-]*)\s*(?:\[[^\]]+\])?\s*(.*)", text)
        if not match:
            continue
        dep, spec = normalize(match[1]), match[2].split("#", 1)[0].strip()
        if spec.startswith(("://", "/")):
            continue
        deps.add(dep)
        if not re.fullmatch(r"==\s*[\w.+-]+", spec):
            continue
        spec = spec.replace(" ", "")
        if dep in pins and pins[dep] != spec:
            unit.emit(
                "DW305",
                number,
                msg("pins", dep),
                dep,
                0.95,
            )
        pins[dep] = spec


def _yaml_keys(src, unit):
    # Deliberately handle only plain block mappings, not arbitrary YAML syntax.
    # Refuse the entire document if sequences, multiline scalars or anchors
    # could invalidate indentation-based scope.
    stack = []
    seen = set()
    matches = []
    for number, raw in enumerate(src.text.split("\n"), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"( *)([\w.-]+):(?:\s+(.*))?", raw.rstrip())
        if not match or (match[3] or "").startswith(("|", ">", "*", "&", "[", "{", "'", '"')):
            return
        depth, key = len(match[1]), match[2]
        while stack and stack[-1][0] >= depth:
            stack.pop()
        path = (*(item[1] for item in stack), key)
        if path in seen:
            matches.append((number, path))
        seen.add(path)
        stack.append((depth, key))
    for line, path in matches:
        unit.emit(
            "DW305",
            line,
            msg("yaml_duplicate"),
            ".".join(path),
            0.88,
        )


@dataclass
class Project:
    paths: frozenset[str]
    manifests: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    packages: dict[str, dict] = field(default_factory=dict)
    locks: dict[str, dict] = field(default_factory=dict)
    workspaces: set[str] = field(default_factory=set)
    inventory: Inventory = field(default_factory=Inventory)
    unresolved: bool = False
    uncertain: set[str] = field(default_factory=set)

    def parse(self, src: Source) -> Unit:
        path = PurePosixPath(src.path)
        ext, name = path.suffix.lower(), path.name
        if ext in DOC_EXT:
            return _document(src)
        data, unit = _config(src, ext)
        if not unit.valid:
            if MANIFEST.match(name):
                self.unresolved = True
            return unit
        if MANIFEST.match(name) or name == "package-lock.json":
            self._manifest(path, data, src, unit)
        elif name.startswith(".env.") or ext in {".properties", ".ini", ".cfg"}:
            _settings(src, unit)
        elif ext in {".yaml", ".yml"}:
            _yaml_keys(src, unit)
        return unit

    def _manifest(self, path, data, src, unit):
        folder, name = str(path.parent), path.name
        if name == "package.json":
            self.packages[folder] = data
            if isinstance(data.get("name"), str):
                self.workspaces.add(data["name"])
            deps = {key for section in DEP_FIELDS for key in _dict(data.get(section))}
            self.manifests[folder, "js"] = deps
        elif name == "package-lock.json":
            self.locks[folder] = _dict(_dict(data.get("packages")).get(""))
        elif name == "pyproject.toml":
            if (
                "project" in data
                or "poetry" in _dict(data.get("tool"))
                or "dependency-groups" in data
            ):
                self.manifests.setdefault((folder, "py"), set()).update(_pydeps(data))
        elif name.startswith("requirements"):
            deps = self.manifests.setdefault((folder, "py"), set())
            _requirements(src, deps, unit)

    def compare_locks(self, sources, units):
        for folder in sorted(self.packages.keys() & self.locks.keys()):
            package, lock = self.packages[folder], self.locks[folder]
            if not lock:
                continue
            path = str(PurePosixPath(folder, "package.json"))
            for section in DEP_FIELDS:
                actual, recorded = _dict(package.get(section)), _dict(lock.get(section))
                for name in sorted(actual.keys() | recorded.keys()):
                    if actual.get(name) != recorded.get(name):
                        units[path].emit(
                            "DW305",
                            _line(sources[path].text, f'"{name}"'),
                            msg("lock_mismatch", section, name),
                            f"{section}:{name}",
                            confirmed=True,
                        )

    def dependencies(self):
        if not self.manifests or self.unresolved:
            return None
        return {
            f"{ecosystem}:{name}"
            for (_, ecosystem), deps in self.manifests.items()
            for name in deps
        }

    def _deps(self, path, language):
        return next(
            (
                self.manifests[str(parent), language]
                for parent in PurePosixPath(path).parents
                if (str(parent), language) in self.manifests
            ),
            None,
        )

    def imports(self, src: Source, unit: Unit, read, units):
        if unit.language not in {"Python", "JavaScript", "TSX", "TypeScript"}:
            return
        python = unit.language == "Python"
        deps = self._deps(src.path, "py" if python else "js")
        checked = set()
        checked_calls = set()
        missing_modules = set()
        external = set()
        for item in unit.imports:
            key = (item.name, item.symbol, item.alias)
            if item.optional or key in checked or item.name in missing_modules:
                continue
            checked.add(key)
            target = (self._python if python else self._javascript)(
                src.path, item, unit, deps, external
            )
            if target is MISSING_MODULE:
                missing_modules.add(item.name)
                continue
            if not target or not item.symbol or item.symbol == "*":
                continue
            self._binding(src, unit, item, target, units.get(target), read, checked_calls)

    def _binding(self, src, unit, item, target, module, read, checked_calls):
        if module and not module.valid:
            self.uncertain.add(src.path)
            return
        if unit.language == "Python":
            data = read(target)
            if data is None:
                self.uncertain.add(src.path)
                return
            names = _names(data)
        else:
            names = module.exports if module else None
        _check_symbol(unit, item, target, names)
        if module and item.alias not in checked_calls:
            _check_methods(unit, item, target, module)
            checked_calls.add(item.alias)

    def _python(self, path, item, unit, deps, external):
        mod = item.name.lstrip(".")
        depth = len(item.name) - len(mod)
        stem = mod.replace(".", "/")
        top = mod.split(".")[0]
        if top in sys.stdlib_module_names and not depth:
            return
        roots, bases, target, submodule = self._lookup(path, item, stem, depth)
        if submodule:
            return None
        if target:
            return target
        if mod and self.directories.intersection(bases):
            return
        return self._unresolved_python(item, unit, deps, external, roots, top, mod, depth)

    def _unresolved_python(self, item, unit, deps, external, roots, top, mod, depth):
        if depth or (top and any(str(root / top) in self.directories for root in roots)):
            unit.emit(
                "DW102",
                item.line,
                msg("module_py", item.name, " " + item.symbol if item.symbol else ""),
                f"{item.name}:{item.symbol}",
                0.92,
            )
            return MISSING_MODULE if mod else None
        self._external_python(item, unit, deps, external, top)
        return None

    def _external_python(self, item, unit, deps, external, top):
        if top in external:
            return
        external.add(top)
        if self.inventory.missing("py", top):
            _absent(unit, item, top, "site-packages")
            return None
        name = normalize(top)
        if deps is not None and name and not {name, PY_DIST.get(name, name)} & deps:
            unit.emit(
                "DW103",
                item.line,
                msg("dependency_py", top),
                top,
                0.76,
            )

    def _lookup(self, path, item, stem, depth):
        parents = list(PurePosixPath(path).parents)
        if depth:
            roots = [parents[depth - 1]] if depth <= len(parents) else []
        else:
            roots = [PurePosixPath("."), PurePosixPath("src"), *parents]
        bases = [str(root / stem) for root in roots]
        target = next(
            (
                candidate
                for base in bases
                for candidate in (
                    base + ".py",
                    base + ".pyi",
                    str(PurePosixPath(base, "__init__.py")),
                    str(PurePosixPath(base, "__init__.pyi")),
                )
                if candidate in self.paths
            ),
            None,
        )
        submodule = any(
            str(PurePosixPath(base, item.symbol + suffix)) in self.paths
            for suffix in (".py", ".pyi", "/__init__.py")
            for base in bases
        )
        return roots, bases, target, submodule

    @property
    def directories(self):
        if not hasattr(self, "_dirs"):
            self._dirs = {str(p) for path in self.paths for p in PurePosixPath(path).parents}
        return self._dirs

    def _javascript(self, path, item, unit, deps, external):
        module = item.name.split("?", 1)[0]
        if module.startswith("."):
            return self._relative_js(path, module, item, unit)
        if not module or module.startswith(("/", "node:", "#", "@/", "~")) or ":" in module:
            return
        name = "/".join(module.split("/")[:2]) if module.startswith("@") else module.split("/")[0]
        if name in NODE_BUILTINS or name in self.workspaces:
            return
        if name in external or not re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", name):
            return
        external.add(name)
        self._external_javascript(item, unit, deps, name)
        return None

    def _external_javascript(self, item, unit, deps, name):
        if self.inventory.missing("js", name):
            _absent(unit, item, name, "node_modules")
        elif deps is not None and name not in deps:
            unit.emit(
                "DW103",
                item.line,
                msg("dependency_js", name),
                name,
                0.84,
            )

    def _relative_js(self, path, module, item, unit):
        base = posixpath.normpath(posixpath.join(posixpath.dirname(path), module))
        candidates = {base, base + "/package.json"}
        for ext in JS_EXT:
            candidates.update([base + ext, base + "/index" + ext])
            if base.endswith((".js", ".jsx", ".mjs", ".cjs")):
                candidates.add(posixpath.splitext(base)[0] + ext)
        matches = candidates & self.paths
        if not matches:
            unit.emit(
                "DW102",
                item.line,
                msg("module_js", module),
                module,
                0.95,
            )
            return MISSING_MODULE
        # Multiple candidates require tsconfig or bundler resolution.
        return next(iter(matches)) if len(matches) == 1 else None


def _absent(unit, item, name, folder):
    unit.emit(
        "DW109",
        item.line,
        msg("inventory", name, folder),
        name,
        0.9,
    )


def _check_symbol(unit, item, target, names):
    if names is not None and item.symbol not in names:
        unit.emit(
            "DW107",
            item.line,
            msg("symbol", item.symbol, target),
            f"{item.name}:{item.symbol}",
            0.92,
        )


def _check_methods(unit, item, target, module):
    members = module.classes.get(item.symbol)
    if members is None:
        return
    for call in unit.calls:
        if (
            call.receiver == item.alias
            and call.method not in members
            and not call.method.startswith("__")
        ):
            unit.emit(
                "DW104",
                call.line,
                msg("method_import", item.symbol, target, call.method),
                f"{item.symbol}.{call.method}",
                0.88,
            )


@lru_cache(maxsize=64)
def _names(text):
    return local_names(text)
