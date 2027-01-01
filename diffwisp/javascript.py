"""Tree-sitter facts for JavaScript, JSX, TypeScript and TSX."""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from pathlib import PurePosixPath

from .diff import marker, setting
from .messages import msg
from .model import Function, Import, MethodCall, Source, Unavailable, Unit, digest
from .python import SUCCESS

FUN = {
    "function_declaration",
    "function_expression",
    "arrow_function",
    "generator_function_declaration",
    "method_definition",
    "generator_function",
}
LOOPS = {"for_statement", "for_in_statement", "while_statement", "do_statement"}
BRANCH = {*LOOPS, "if_statement", "ternary_expression", "switch_case", "catch_clause"}


@lru_cache(maxsize=3)
def _language(name: str):
    try:
        from tree_sitter import Language

        if name == "JavaScript":
            import tree_sitter_javascript

            return Language(tree_sitter_javascript.language())
        import tree_sitter_typescript as ts

        return Language(ts.language_tsx() if name == "TSX" else ts.language_typescript())
    except (ImportError, ValueError) as exc:
        raise Unavailable(
            "Tree-sitter unavailable. Install Diffwisp with its parser dependencies."
        ) from exc


def text(node):
    return node.text.decode("utf-8", errors="replace") if node else ""


def field(node, key):
    return node.child_by_field_name(key) if node else None


def line(node):
    return node.start_point[0] + 1


def walk(root, *, own=False):
    stack = [root]
    while stack:
        n = stack.pop()
        yield n
        if not own or n == root or n.type not in FUN:
            stack.extend(reversed(n.named_children))


def ancestor(node, kinds, stop=()):
    while (node := node.parent) is not None:
        if node.type in kinds:
            return node
        if node.type in stop:
            return None
    return None


def children(node):
    return [n for n in node.named_children if n.type != "comment"] if node else []


def string(node):
    if node and node.type == "string":
        return text(node)[1:-1]
    return ""


def shape(root):
    """Discard comments and spacing but retain operators and literal values."""
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "comment":
            continue
        if not node.child_count:
            yield text(node)
        else:
            stack.extend(reversed(node.children))


def _branch(n):
    return n.type in BRANCH or (
        n.type == "binary_expression" and text(field(n, "operator")) in {"&&", "||", "??"}
    )


def _class_info(nodes):
    result = {}
    for cls in nodes:
        if cls.type != "class_declaration":
            continue
        name = text(field(cls, "name"))
        if not name or any(c.type in {"class_heritage", "decorator"} for c in cls.named_children):
            continue
        members = _members(cls)
        if members is not None:
            result[name] = members | {"toString", "valueOf", "hasOwnProperty", "constructor"}
    return result


def _members(cls):
    members = set()
    for item in walk(cls):
        if item.type in {"computed_property_name", "index_signature", "decorator"}:
            return None
        if item.type in {"method_definition", "public_field_definition", "field_definition"}:
            members.add(text(field(item, "name") or field(item, "property")))
        if item.type == "assignment_expression":
            target = text(field(item, "left"))
            if target.startswith("this."):
                members.add(target[5:])
    return members


def _declaration(node):
    if node.type in {"arrow_function", "function_expression"} and node.parent.type in {
        "variable_declarator",
        "pair",
    }:
        return text(field(node.parent, "name") or field(node.parent, "key"))
    return text(field(node, "name"))


def _return_value(one, body):
    if one and one.type == "return_statement":
        values = children(one)
        return values[0] if values else None
    return one if body.type != "statement_block" else None


def _body_kind(body):
    statements = children(body) if body.type == "statement_block" else [body]
    if not statements:
        return "empty"
    if len(statements) != 1:
        return ""
    one = statements[0]
    value = _return_value(one, body)
    if one.type == "throw_statement" and re.search(
        r"not implemented|todo|placeholder", text(one), re.I
    ):
        return "placeholder"
    if string(value).lower() in {"not implemented", "todo", "placeholder", "mock"}:
        return "placeholder"
    if value and (
        value.type == "true"
        or re.fullmatch(r"\{\s*(?:ok|success)\s*:\s*true\s*,?\s*\}", text(value))
    ):
        return "success"
    return ""


def _implementation(kind, name, qualified, node, unit, source):
    if kind == "empty" and name != "constructor":
        unit.emit("DW203", line(node), msg("empty_js", qualified), qualified, confirmed=True)
    elif kind == "placeholder":
        unit.emit(
            "DW301",
            line(node),
            msg("placeholder", qualified),
            qualified,
            confirmed=True,
        )
    elif kind == "success" and SUCCESS.match(name) and not source.is_test:
        unit.emit(
            "DW105",
            line(node),
            msg("success_js", qualified),
            qualified,
            0.86,
        )


def _public(node, name, source):
    return bool(
        ancestor(node, {"export_statement"}) is not None
        and not source.is_test
        and not name.startswith(("_", "#"))
        and not any(
            text(c) in {"private", "protected"}
            for c in node.children
            if c.type == "accessibility_modifier"
        )
    )


def _function(unit, node, source, threshold):
    body = field(node, "body")
    if not body:
        return
    name = _declaration(node)
    cls = ancestor(node, {"class_declaration"}, FUN)
    qualified = f"{text(field(cls, 'name'))}.{name}" if cls else name
    own = list(walk(body, own=True))
    count = sum(_branch(n) for n in own)
    if count + 1 > threshold:
        label = qualified or "Anonymous function"
        unit.emit(
            "DW206",
            line(node),
            msg("complexity", label, count + 1, threshold),
            label,
            confirmed=True,
        )
    if not name:
        return
    kind = _body_kind(body)
    _implementation(kind, name, qualified, node, unit, source)
    if ancestor(node, FUN) is None:
        public = _public(node, name, source)
        signature = digest("\0".join(shape(body))) if len(own) >= 15 and not source.is_test else ""
        unit.functions.append(
            Function(
                qualified,
                line(node),
                signature,
                public,
                decisions=count,
                stub=bool(kind),
            )
        )


def _test(unit, node, callee, args):
    if not re.fullmatch(r"(?:it|test)(?:\.(?:skip|todo|only|concurrent))?", callee) or not args:
        return
    title = string(args[0])
    if not title:
        return
    if callee.endswith((".skip", ".todo")):
        unit.emit(
            "DW403",
            line(node),
            msg("inactive_js", callee),
            digest(title),
            confirmed=True,
        )
    checks = sum(
        n.type == "call_expression"
        and text(field(n, "function")).split(".")[0] in {"expect", "assert", "should"}
        for n in walk(node)
    )
    unit.functions.append(Function(title, line(node), test=True, assertions=checks))


def _call(unit, node, source, classes, instances):
    fn = field(node, "function")
    args = children(field(node, "arguments"))
    name = text(fn)
    if name in {"require", "import"} and args and string(args[0]):
        unit.imports.append(
            Import(
                string(args[0]),
                line(node),
                optional=ancestor(node, {"try_statement"}, FUN) is not None,
            )
        )
    if source.is_test:
        _test(unit, node, name, args)
    if fn and fn.type == "member_expression":
        recv, method = _member(unit, node, fn, classes, instances)
        _record_route(unit, node, recv, method, args)
    _boundary(unit, node, name, source)


def _member(unit, node, fn, classes, instances):
    obj, method = field(fn, "object"), text(field(fn, "property"))
    recv = text(obj)
    scope = ancestor(node, FUN)
    cls = None
    if obj.type == "new_expression":
        cls = text(field(obj, "constructor"))
    elif obj.type == "this":
        cls = text(field(ancestor(node, {"class_declaration"}), "name"))
    elif obj.type == "identifier":
        cls = instances.get((scope, recv))
    if cls and cls not in classes and method:
        unit.calls.append(MethodCall(cls, method, line(node)))
    if cls in classes and method and method not in classes[cls]:
        unit.emit(
            "DW104",
            line(node),
            msg("method_js", cls, method),
            f"{cls}.{method}",
            0.91,
        )
    return recv, method


def _record_route(unit, node, recv, method, args):
    if (
        recv.split(".")[-1] in {"app", "server", "router", "api"}
        and method in {"get", "put", "post", "delete", "patch"}
        and args
        and string(args[0]).startswith("/")
    ):
        unit.routes[f"{method.upper()} {string(args[0])}"] = line(node)


def _boundary(unit, node, name, source):
    if (
        not source.is_test
        and name in {"fetch", "axios.get", "axios.post", "fs.promises.readFile"}
        and ancestor(node, {"try_statement"}, FUN) is None
    ):
        statement = ancestor(
            node, {"expression_statement", "lexical_declaration", "return_statement"}, FUN
        )
        if ".catch(" not in text(statement):
            unit.emit(
                "DW303",
                line(node),
                msg("boundary_js", name),
                name,
                0.63,
            )
    if name.endswith("Sync") and name.startswith("fs."):
        fn_node = ancestor(node, FUN)
        if fn_node and any(c.type == "async" for c in fn_node.children):
            unit.emit("DW502", line(node), msg("blocking_js", name), name, 0.93)


def _declared_names(decl):
    if decl.type in {"lexical_declaration", "variable_declaration"}:
        variables = [field(var, "name") for var in children(decl)]
        if any(not name or name.type != "identifier" for name in variables):
            return None
        return {text(name) for name in variables}
    if name := field(decl, "name"):
        return {text(name)}
    return None


def _exports(root):
    """Named ES exports only. Re-export stars and CommonJS require a full resolver."""
    names = set()
    for node in children(root):
        if node.type != "export_statement":
            continue
        if any(c.type == "*" for c in node.children):
            return None
        if any(c.type == "default" for c in node.children):
            names.add("default")
            continue
        decl = field(node, "declaration")
        if decl:
            exported = _declared_names(decl)
            if exported is None:
                return None
            names.update(exported)
        names.update(_export_specifiers(node))
    return names or None


def _export_specifiers(node):
    # Export lists can contain aliases and type-only specifiers.
    for item in walk(node):
        if item.type == "export_specifier":
            yield text(field(item, "alias") or field(item, "name"))


def _imports(unit, node):
    module = string(field(node, "source"))
    if not module:
        return
    specifiers = [n for n in walk(node) if n.type == "import_specifier"]
    if not specifiers:
        unit.imports.append(Import(module, line(node)))
    for spec in specifiers:
        name = text(field(spec, "name"))
        alias = text(field(spec, "alias")) or name
        unit.imports.append(Import(module, line(spec), name, alias=alias))


def _nested_loop(unit, node):
    outer = ancestor(node, LOOPS, FUN)
    if not outer:
        return
    if node.type == "for_in_statement":
        collection = field(node, "right")
        if not collection or collection.type not in {
            "identifier",
            "member_expression",
            "subscript_expression",
        }:
            return
        outer_name = text(field(outer, "left"))
        if outer_name and any(
            text(n) == outer_name for n in walk(collection) if n.type == "identifier"
        ):
            return
    elif node.type != "for_statement":
        return
    unit.emit(
        "DW501",
        line(node),
        msg("nested_js", line(outer)),
        digest(text(node)),
        0.6,
    )


def _parse_failure(root, nodes, unit):
    bad = next((n for n in nodes if n.is_error or n.is_missing), root)
    if bad == root:
        bad = next((n for n in reversed(nodes) if n.has_error), root)
    unit.emit("DW101", line(bad), msg("parser_js", unit.language), bad.type, 0.97)
    unit.valid = False
    return unit


def analyze(source: Source, threshold=12) -> Unit:
    ext = PurePosixPath(source.path).suffix.lower()
    language = (
        "TSX" if ext == ".tsx" else "TypeScript" if ext in {".ts", ".mts", ".cts"} else "JavaScript"
    )
    unit = Unit(language, categories={"correctness"})
    grammar = _language(language)
    from tree_sitter import Parser

    root = Parser(grammar).parse(source.text.encode()).root_node
    nodes = list(walk(root))
    if root.has_error:
        return _parse_failure(root, nodes, unit)

    unit.categories.update({"maintainability", "reliability", "performance"})
    unit.semantic_hash = digest("\0".join(shape(root)))
    unit.complexity = sum(n.type in FUN or _branch(n) for n in nodes)
    identifiers = Counter(
        text(n)
        for n in nodes
        if n.type in {"identifier", "shorthand_property_identifier", "type_identifier"}
    )
    classes, instances = _class_info(nodes), {}
    unit.classes = classes
    unit.exports = _exports(root)
    _visit(nodes, source, threshold, unit, classes, instances, identifiers)
    return unit


def _visit(nodes, source, threshold, unit, classes, instances, identifiers):
    for n in nodes:
        if n.type == "comment":
            marker(unit, text(n), line(n))
        elif n.type in {"import_statement", "export_statement"}:
            _imports(unit, n)
        elif n.type in FUN:
            _function(unit, n, source, threshold)
        elif n.type == "variable_declarator":
            _variable(n, unit, source, identifiers, instances)
        elif n.type == "assignment_expression":
            instances.pop((ancestor(n, FUN), text(field(n, "left"))), None)
        elif n.type == "call_expression":
            _call(unit, n, source, classes, instances)
        else:
            _statement(n, unit)


def _statement(n, unit):
    if n.type == "catch_clause" and not children(field(n, "body")):
        fn = ancestor(n, FUN)
        owner = _declaration(fn) if fn else ""
        unit.emit("DW302", line(n), msg("catch"), f"{owner}:catch", confirmed=True)
    elif n.type in LOOPS:
        _nested_loop(unit, n)
    elif n.type == "binary_expression":
        _comparison(n, unit)


def _literal_setting(value):
    if value and value.type == "number" and re.fullmatch(r"\d{1,6}", text(value)):
        return int(text(value))
    return string(value)


def _variable(n, unit, source, identifiers, instances):
    left = field(n, "name")
    if not left or left.type != "identifier":
        return
    name, value = text(left), field(n, "value")
    scope = ancestor(n, FUN)
    if value and value.type == "new_expression":
        instances[scope, name] = text(field(value, "constructor"))
    if source.is_test:
        return
    setting(unit, name, _literal_setting(value), line(n))
    if scope and not name.startswith("_") and identifiers[name] == 1 and identifiers["eval"] == 0:
        unit.emit(
            "DW201",
            line(n),
            msg("unused_js", name),
            name,
            0.91,
        )


def _comparison(n, unit):
    if text(field(n, "operator")) in {
        "===",
        "!==",
        "==",
        "!=",
    }:
        left, right = field(n, "left"), field(n, "right")
        if left.type == "identifier" and text(left) == text(right):
            unit.emit(
                "DW108",
                line(n),
                msg("same", text(left)),
                text(left),
                0.7,
            )
