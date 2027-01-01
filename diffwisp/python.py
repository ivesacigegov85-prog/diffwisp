"""Python AST facts. Target files are parsed, never imported or executed."""

from __future__ import annotations

import ast
import io
import re
import symtable
import tokenize
import warnings

from .diff import marker, setting
from .messages import msg
from .model import Function, Import, MethodCall, Source, Unit, digest

FUN = (ast.FunctionDef, ast.AsyncFunctionDef)
LOOPS = (ast.For, ast.AsyncFor, ast.While)
BRANCH = (ast.If, ast.IfExp, ast.ExceptHandler, ast.comprehension, ast.match_case, *LOOPS)
DYNAMIC = {"__getattr__", "__getattribute__", "__setattr__"}
SKIP_DECS = {"abstractmethod", "abstractstaticmethod", "abstractclassmethod", "overload", "stub"}
SUCCESS = re.compile(
    r"^(?:is_|has_|can_|save|send|upload|create|delete|check|verify|auth|validate|pay|charge|commit|write|update|connect|submit|process|execute|persist|register|sync)",
    re.I,
)


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value)}.{node.attr}"
    if isinstance(node, ast.Call):
        return dotted(node.func)
    return ""


def literal(node):
    return node.value if isinstance(node, ast.Constant) else None


def _own(nodes):
    todo = list(reversed(nodes))
    while todo:
        node = todo.pop()
        yield node
        if not isinstance(node, (*FUN, ast.ClassDef, ast.Lambda)):
            todo.extend(reversed(list(ast.iter_child_nodes(node))))


def decisions(nodes):
    return sum(
        isinstance(n, BRANCH) + (len(n.values) - 1 if isinstance(n, ast.BoolOp) else 0)
        for n in nodes
    )


def _success(node):
    if literal(node) is True:
        return True
    # A dictionary can carry calls, unpackings or computed expressions. Such
    # a body can still perform work or override a literal success field.
    if not isinstance(node, ast.Dict) or not all(
        isinstance(v, ast.Constant) for v in (*node.keys, *node.values)
    ):
        return False
    pairs = {literal(k): literal(v) for k, v in zip(node.keys, node.values, strict=True)}
    return pairs.get("ok") is True or pairs.get("success") is True


def _is_empty(node):
    return isinstance(node, ast.Pass) or (
        isinstance(node, ast.Expr) and literal(node.value) is Ellipsis
    )


def _assigned_members(node):
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    for target in targets:
        if isinstance(target, ast.Name):
            yield target.id
        elif isinstance(target, ast.Attribute):
            yield target.attr


def _members(cls):
    if cls.bases or cls.keywords or cls.decorator_list:
        return None
    members = {n.name for n in cls.body if isinstance(n, (*FUN, ast.ClassDef))}
    if members & DYNAMIC:
        return None
    for node in ast.walk(cls):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            members.update(_assigned_members(node))
        if isinstance(node, ast.Call) and dotted(node.func) == "setattr":
            return None
    return members | set(dir(object))


def _assignments(nodes):
    targets = {}
    for item in nodes:
        if isinstance(item, ast.Assign) and len(item.targets) == 1:
            target = item.targets[0]
        elif isinstance(item, ast.AnnAssign) and item.value:
            target = item.target
        else:
            continue
        if isinstance(target, ast.Name) and not target.id.startswith("_"):
            targets[target.id] = item.lineno
    return targets


def _check_locals(unit, node, table, captured):
    nodes = list(_own(node.body))
    if any(
        isinstance(n, ast.Call) and dotted(n.func) in {"locals", "vars", "eval", "exec"}
        for n in nodes
    ):
        return
    targets = _assignments(nodes)
    # Some Python versions inline comprehensions. An AST Load is still a use,
    # even if the owning symbol table has no independent reference record.
    reads = {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    ignored = captured | reads
    for symbol in table.get_symbols():
        name = symbol.get_name()
        if name not in targets or name in ignored:
            continue
        if symbol.is_local() and not symbol.is_referenced() and not symbol.is_parameter():
            unit.emit(
                "DW201",
                targets[name],
                msg("unused_py", name, node.name),
                f"{node.name}:{name}",
                0.95,
            )


def _unused(source, unit, root, scopes):
    if source.is_test:
        return

    def visit(table):
        children = [visit(c) for c in table.get_children()]
        captured = {name for names in children for name in names}
        node = scopes.get((table.get_name(), table.get_lineno()))
        if node and not node.name.startswith("test"):
            _check_locals(unit, node, table, captured)
        return {s.get_name() for s in table.get_symbols() if s.is_free()} | captured

    visit(root)


def _collection(expr):
    """Recognize variable-size collections without guessing about arbitrary calls."""
    if isinstance(expr, (ast.Name, ast.Attribute, ast.Subscript)):
        return True
    if isinstance(expr, ast.Call):
        fn = dotted(expr.func).split(".")[-1]
        if fn in {"items", "values", "keys"}:
            return True
        if fn in {"enumerate", "reversed", "sorted", "range", "zip"}:
            return any(isinstance(n, ast.Name) for arg in expr.args for n in ast.walk(arg))
    return False


def _names_in(expr):
    return {part.id for part in ast.walk(expr) if isinstance(part, ast.Name)}


def _small_collections(tree):
    """A short tuple of constants has a fixed iteration count."""
    return {
        stmt.targets[0].id
        for stmt in tree.body
        if isinstance(stmt, ast.Assign)
        and len(stmt.targets) == 1
        and isinstance(stmt.targets[0], ast.Name)
        and isinstance(stmt.value, ast.Tuple)
        and len(stmt.value.elts) <= 8
        and all(isinstance(v, ast.Constant) for v in stmt.value.elts)
    }


def _loop_bindings(outer, inner):
    # Track aliases of a collection derived from the current parent.
    bound = _names_in(outer.target)
    for stmt in outer.body:
        if stmt.lineno >= inner.lineno:
            break
        if isinstance(stmt, ast.Assign) and bound & _names_in(stmt.value):
            for target in stmt.targets:
                bound |= _names_in(target)
    return bound


def _independent_loops(outer, inner, fixed):
    if not isinstance(outer, (ast.For, ast.AsyncFor)) or not isinstance(
        inner, (ast.For, ast.AsyncFor)
    ):
        return False
    if not _collection(outer.iter) or not _collection(inner.iter):
        return False
    if any(isinstance(n, ast.Name) and n.id in fixed for n in (outer.iter, inner.iter)):
        return False
    return not _names_in(inner.iter) & _loop_bindings(outer, inner)


def _body_kind(body):
    if not body or all(_is_empty(n) for n in body):
        return "empty"
    if len(body) != 1:
        return ""
    stmt = body[0]
    if isinstance(stmt, ast.Raise) and dotted(stmt.exc).endswith("NotImplementedError"):
        return "placeholder"
    return _return_kind(stmt.value) if isinstance(stmt, ast.Return) else ""


def _return_kind(node):
    value = literal(node)
    if dotted(node) == "NotImplemented" or value is Ellipsis:
        return "placeholder"
    if isinstance(value, str) and value.lower() in {
        "todo",
        "not implemented",
        "placeholder",
        "mock",
    }:
        return "placeholder"
    return "success" if _success(node) else ""


def _assertion(node):
    if not isinstance(node, ast.Call):
        return isinstance(node, ast.Assert)
    callee = dotted(node.func)
    return callee.split(".")[-1].startswith("assert") or callee in {"pytest.raises", "pytest.fail"}


def _record_function(unit, node, name, kind, is_test, decorators, count, threshold):
    if kind == "empty":
        unit.emit(
            "DW203",
            node.lineno,
            msg("empty_py", name),
            name,
            confirmed=True,
        )
    elif kind == "placeholder":
        unit.emit(
            "DW301",
            node.lineno,
            msg("placeholder", name),
            name,
            confirmed=True,
        )
    elif kind == "success" and not is_test and SUCCESS.match(node.name):
        unit.emit(
            "DW105",
            node.lineno,
            msg("success_py", name),
            name,
            0.86,
        )
    if is_test and decorators & {"skip", "skipif", "skipIf", "skipUnless", "xfail"}:
        unit.emit("DW403", node.lineno, msg("inactive_py", name), name, 0.82)
    if count + 1 > threshold:
        unit.emit(
            "DW206",
            node.lineno,
            msg("complexity", name, count + 1, threshold),
            name,
            confirmed=True,
        )


def _route(decorator, routes):
    if (
        not isinstance(decorator, ast.Call)
        or not isinstance(decorator.func, ast.Attribute)
        or not decorator.args
    ):
        return
    method, url = decorator.func.attr.upper(), literal(decorator.args[0])
    if (
        method not in {"GET", "POST", "PATCH", "DELETE", "PUT", "ROUTE"}
        or not isinstance(url, str)
        or not url.startswith("/")
    ):
        return
    for verb in _verbs(decorator, method):
        routes[f"{verb} {url}"] = decorator.lineno


def _verbs(decorator, method):
    for kw in decorator.keywords:
        if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
            return [literal(v).upper() for v in kw.value.elts if isinstance(literal(v), str)]
    return ["GET" if method == "ROUTE" else method]


def _is_abstract(path, decorators, cls):
    return bool(
        decorators & SKIP_DECS
        or path.endswith(".pyi")
        or (cls and any(dotted(b).endswith("Protocol") for b in cls.bases))
    )


def _is_public(src, name, cls):
    return not src.is_test and not name.startswith("_") and not (cls and cls.name.startswith("_"))


class PythonVisitor(ast.NodeVisitor):
    def __init__(self, source: Source, unit: Unit, tree: ast.Module, threshold: int):
        self.src = source
        self.u = unit
        self.classes = {n.name: _members(n) for n in tree.body if isinstance(n, ast.ClassDef)}
        unit.classes = {k: v for k, v in self.classes.items() if v is not None}
        self.instances = {}
        self.scopes = {}
        self.parents = []
        self.threshold = threshold
        self.fixed = _small_collections(tree)

    def visit(self, node):
        self.parents.append(node)
        try:
            return super().visit(node)
        finally:
            self.parents.pop()

    def enclosing(self, types):
        return next((p for p in reversed(self.parents[:-1]) if isinstance(p, types)), None)

    def guarded(self):
        for index in range(len(self.parents) - 2, -1, -1):
            node = self.parents[index]
            if isinstance(node, FUN):
                break
            if (
                isinstance(node, (ast.Try, ast.TryStar))
                and node.handlers
                and self.parents[index + 1] in node.body
            ):
                return True
            if isinstance(node, (ast.With, ast.AsyncWith)) and any(
                dotted(item.context_expr).split(".")[-1] == "suppress" for item in node.items
            ):
                return True
        return False

    def visit_Import(self, node):
        for alias in node.names:
            self.u.imports.append(Import(alias.name, node.lineno, optional=self.guarded()))

    def visit_ImportFrom(self, node):
        for alias in node.names:
            module = "." * node.level + (node.module or "")
            self.u.imports.append(
                Import(module, node.lineno, alias.name, self.guarded(), alias.asname or alias.name)
            )

    def visit_ExceptHandler(self, node):
        if all(_is_empty(n) for n in node.body):
            typename = dotted(node.type) or (
                "multiple exceptions" if node.type else "all exceptions"
            )
            self.u.emit(
                "DW302",
                node.lineno,
                msg("except", typename),
                ".".join(
                    [n.name for n in self.parents if isinstance(n, (*FUN, ast.ClassDef))]
                    + [typename]
                ),
                confirmed=True,
            )
        self.generic_visit(node)

    def visit_Assign(self, node):
        self.generic_visit(node)
        for target in node.targets:
            self.assign(target, node.value, node.lineno)

    def visit_AnnAssign(self, node):
        self.generic_visit(node)
        if node.value:
            self.assign(node.target, node.value, node.lineno)

    def assign(self, target, value, line):
        if not isinstance(target, (ast.Attribute, ast.Name)):
            return
        name = dotted(target)
        if not self.src.is_test:
            setting(self.u, name.split(".")[-1], literal(value), line)
        if isinstance(target, ast.Name):
            ctor = dotted(value.func) if isinstance(value, ast.Call) else None
            self.instances[name] = ctor

    def visit_Compare(self, node):
        if (
            len(node.ops) == 1
            and isinstance(node.ops[0], (ast.Eq, ast.NotEq, ast.Is, ast.IsNot))
            and isinstance(node.left, ast.Name)
            and dotted(node.left) == dotted(node.comparators[0])
        ):
            name = dotted(node.left)
            self.u.emit(
                "DW108",
                node.lineno,
                msg("same", name),
                name,
                0.7,
            )
        self.generic_visit(node)

    def visit_For(self, node):
        for ancestor in reversed(self.parents[:-1]):
            if isinstance(ancestor, FUN):
                break
            if isinstance(ancestor, LOOPS):
                if not _independent_loops(ancestor, node, self.fixed):
                    break
                self.u.emit(
                    "DW501",
                    node.lineno,
                    msg("nested_py", ancestor.lineno),
                    digest(ast.dump(node)),
                    0.6,
                )
                break
        self.generic_visit(node)

    visit_While = visit_AsyncFor = visit_For

    def check_method(self, node):
        if isinstance(node.func, ast.Attribute):
            receiver, method = node.func.value, node.func.attr
            cls = None
            if isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Name):
                cls = receiver.func.id
            elif isinstance(receiver, ast.Name):
                if receiver.id in ("self", "cls") and (parent := self.enclosing(ast.ClassDef)):
                    cls = parent.name
                else:
                    cls = self.instances.get(receiver.id)
            if cls and cls not in self.classes:
                self.u.calls.append(MethodCall(cls, method, node.lineno))
            members = self.classes.get(cls)
            if members is not None and method not in members and not method.startswith("__"):
                self.u.emit(
                    "DW104",
                    node.lineno,
                    msg("method_py", cls, method),
                    f"{cls}.{method}",
                    0.93,
                )

    def visit_Call(self, node):
        name = dotted(node.func)
        fn = self.enclosing(FUN)
        self.check_method(node)
        if not self.src.is_test and fn:
            external = name in {
                "requests.get",
                "requests.post",
                "requests.put",
                "requests.delete",
                "httpx.get",
                "httpx.post",
                "urllib.request.urlopen",
                "subprocess.run",
                "subprocess.check_call",
                "subprocess.check_output",
            }
            if external and not self.guarded():
                self.u.emit(
                    "DW303",
                    node.lineno,
                    msg("boundary_py", name, fn.name),
                    f"{fn.name}:{name}",
                    0.62,
                )
            if isinstance(fn, ast.AsyncFunctionDef) and (external or name == "time.sleep"):
                self.u.emit(
                    "DW502",
                    node.lineno,
                    msg("blocking_py", fn.name, name),
                    f"{fn.name}:{name}",
                    0.9,
                )
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self.scopes[node.name, node.lineno] = node
        cls = self.enclosing(ast.ClassDef)
        nested = self.enclosing(FUN)
        name = f"{cls.name}.{node.name}" if cls else node.name
        is_test = self.src.is_test and node.name.startswith("test")
        decs = {dotted(d).split(".")[-1] for d in node.decorator_list}
        abstract = _is_abstract(self.src.path, decs, cls)
        body = node.body[1:] if ast.get_docstring(node, clean=False) is not None else node.body
        nodes = list(_own(body))
        kind = "" if abstract else _body_kind(body)
        count = decisions(nodes)
        _record_function(self.u, node, name, kind, is_test, decs, count, self.threshold)
        if not nested:
            signature = ""
            if len(nodes) >= 18 and not self.src.is_test and not abstract:
                signature = digest(ast.dump(ast.Module(body=body, type_ignores=[])))
            self.u.functions.append(
                Function(
                    name,
                    node.lineno,
                    signature,
                    _is_public(self.src, node.name, cls),
                    is_test,
                    sum(map(_assertion, nodes)),
                    count,
                    bool(kind),
                )
            )
        self.interface(node, name)
        previous, self.instances = self.instances, {}
        self.generic_visit(node)
        self.instances = previous

    visit_AsyncFunctionDef = visit_FunctionDef

    def interface(self, node, name):
        doc = ast.get_docstring(node, clean=False)
        if doc:
            self.u.categories.add("documentation")
            args = node.args
            params = {
                a.arg
                for a in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.kwarg, args.vararg]
                if a
            }
            for offset, text in enumerate(doc.splitlines()):
                match = re.match(r"\s*:param\s+(?:\S+\s+)?(\w+)\s*:", text)
                if match and match[1] not in params and not args.kwarg:
                    self.u.emit(
                        "DW601",
                        node.body[0].lineno + offset,
                        msg("param", name, match[1]),
                        f"{name}:{match[1]}",
                        0.95,
                    )
        for dec in node.decorator_list:
            _route(dec, self.u.routes)


def analyze(source: Source, threshold=12) -> Unit:
    unit = Unit("Python", categories={"correctness"})
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            tree = ast.parse(source.text, filename=source.path)
            root = symtable.symtable(source.text, source.path, "exec")
            compile(tree, source.path, "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as exc:
        message = getattr(exc, "msg", "Invalid Python source")
        unit.emit(
            "DW101",
            max(1, getattr(exc, "lineno", None) or 1),
            msg("parser_py", message),
            digest(message),
            confirmed=True,
        )
        unit.valid = False
        return unit
    unit.categories.update({"maintainability", "reliability", "performance"})
    unit.semantic_hash = digest(ast.dump(tree))
    for token in tokenize.generate_tokens(io.StringIO(source.text).readline):
        if token.type == tokenize.COMMENT:
            marker(unit, token.string, token.start[0])
    visitor = PythonVisitor(source, unit, tree, threshold)
    visitor.visit(tree)
    _unused(source, unit, root, visitor.scopes)
    unit.complexity = sum(isinstance(n, FUN) for n in ast.walk(tree)) + decisions(ast.walk(tree))
    return unit


def _dynamic_export(n):
    if isinstance(n, ast.ImportFrom):
        return any(a.name == "*" for a in n.names)
    if isinstance(n, FUN):
        return n.name == "__getattr__"
    return isinstance(n, ast.Call) and dotted(n.func) in {"globals", "exec", "setattr"}


def local_names(text: str) -> set[str] | None:
    """Return conservative top-level bindings, or unknown for dynamic exports."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
            symbols = symtable.symtable(text, "<module>", "exec")
        if any(_dynamic_export(n) for n in ast.walk(tree)):
            return None
        return {
            s.get_name()
            for s in symbols.get_symbols()
            if s.is_assigned() or s.is_imported() or s.is_namespace()
        }
    except (SyntaxError, ValueError, RecursionError):
        return None
