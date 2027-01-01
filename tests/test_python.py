from unittest import TestCase

from .support import codes, inspect, introduced


class PythonRules(TestCase):
    def test_parser_rejects_illegal_constructs_without_running_them(self):
        for source in ("def bad(:", "return True\n", "x = \n", "async def f():\n yield from []\n"):
            with self.subTest(source=source):
                (issue,) = introduced(source)
                self.assertEqual(issue.rule, "DW101")
                self.assertTrue(issue.confirmed)
                self.assertGreaterEqual(issue.line, 1)

    def test_direct_local_missing_method(self):
        issues = introduced("""class Cart:
    def total(self):
        return self.sum_items()

cart = Cart()
cart.charge()
Cart().ship()
""")
        self.assertEqual([f.line for f in issues], [3, 6, 7])
        self.assertEqual(codes(issues), {"DW104"})
        self.assertTrue(all(not f.confirmed and f.confidence < 1 for f in issues))

    def test_dynamic_or_inherited_members_are_not_assumed_absent(self):
        source = """class Dynamic:
    def __getattr__(self, name):
        return handlers[name]

class Derived(Base):
    def read(self):
        return self.inherited()

Dynamic().anything()
Derived().another()
"""
        self.assertNotIn("DW104", codes(introduced(source)))

    def test_missing_local_import_and_dependency(self):
        src = "from .missing import foo\nimport phantom_http\nimport json\nimport yaml\nfrom .store import unknown\n"
        issues = introduced(
            src,
            "app/main.py",
            **{
                "app/__init__.py": "",
                "app/store.py": "value=3\n",
                "pyproject.toml": '[project]\ndependencies=["PyYAML"]',
            },
        )
        self.assertEqual(codes(issues), {"DW102", "DW103", "DW107"})
        self.assertEqual({f.line for f in issues}, {1, 2, 5})
        self.assertTrue(all(not f.confirmed for f in issues))

    def test_no_manifest_no_dependency_claim(self):
        self.assertFalse(introduced("import internal\n"))
        self.assertNotIn(
            "DW103",
            codes(introduced("import missing\n", **{"pyproject.toml": "[tool.demo]\nx=1\n"})),
        )

    def test_python_module_reexports_valid(self):
        src = "from . import handlers\nfrom .handlers import run\nfrom .lazy import special\n"
        context = {
            "app/__init__.py": "",
            "app/handlers.py": "from plugin import run\n",
            "app/lazy.py": "def __getattr__(self): return 1\n",
        }
        self.assertFalse(introduced(src, "app/module.py", **context))

    def test_unused_locals_and_closures(self):
        src = """def provide():
    shared = 5
    ignored = call()
    _unused = 4
    def read():
        return shared
    return read
"""
        (issue,) = introduced(src)
        self.assertEqual((issue.rule, issue.line), ("DW201", 3))
        self.assertIn("ignored", issue.evidence)
        self.assertFalse(introduced("def f():\n    hidden = 4\n    return locals()\n"))

    def test_comments_only_and_empty_stubs(self):
        src = '''# TODO finish
text = "FIXME"
def stub():
    """Documented only."""
def foo():
    ...
def bar():
    raise NotImplementedError()
def save(data):
    return {"success": True}
'''
        issues = introduced(src)
        self.assertEqual(codes(issues), {"DW203", "DW204", "DW301", "DW105"})
        self.assertEqual(sum(f.rule == "DW204" for f in issues), 1)
        self.assertFalse(next(f for f in issues if f.rule == "DW105").confirmed)

    def test_abstract_and_signature_only_functions(self):
        src = """from abc import abstractmethod
class Shape:
    @abstractmethod
    def area(self): ...
class Repository(Protocol):
    def find(self): ...
"""
        self.assertNotIn("DW203", codes(introduced(src)))
        self.assertNotIn("DW203", codes(introduced("def get() -> bool: ...", "api.pyi")))

    def test_optional_dependency_and_error_boundaries(self):
        src = """def get():
    try:
        import optional_feature
        return requests.get(url)
    except ImportError:
        return None
"""
        self.assertFalse(introduced(src, **{"requirements.txt": "requests\n"}))
        src = """async def get():
    time.sleep(2)
    return requests.get(url)
def persist():
    try:
        store()
    except Exception:
        pass
"""
        self.assertEqual(codes(introduced(src)), {"DW502", "DW303", "DW302"})

    def test_literal_config_omits_values(self):
        source = 'API_KEY = "fake-key-without-value"\nBASE_URL = "https://example.invalid"\nPORT = 8787\n'
        issues = introduced(source)
        self.assertEqual(len(issues), 3)
        self.assertEqual(codes(issues), {"DW304"})
        self.assertFalse(any("fake-key" in f.evidence or "https:" in f.evidence for f in issues))

    def test_duplicates_require_substantial_body(self):
        body = "(values):\n    subtotal = sum(values)\n    tax = subtotal * 0.1\n    return round(subtotal + tax, 2)\n"
        issues = introduced("def compute" + body, **{"original.py": "def total" + body})
        self.assertEqual(codes(issues), {"DW202"})
        self.assertIn("original.py:1", issues[0].evidence)
        self.assertFalse(introduced("def a(): return 1\ndef b(): return 1\n"))

    def test_docs_params_and_routes(self):
        src = '''@app.get("/cart")
def load(user):
    """:param uid: Account"""
    return user
'''
        self.assertEqual(codes(introduced(src)), {"DW601"})
        old = {"api.py": src, "README.md": "Use GET /cart"}
        result = inspect(old, old | {"api.py": src.replace("/cart", "/v2/cart")})
        self.assertTrue(
            any(f.rule == "DW601" and f.path == "README.md" for f in result.introduced())
        )

    def test_loop_and_comparison_heuristics_are_uncertain(self):
        issues = introduced(
            "for x in rows:\n    for y in cols:\n        if x == x:\n            use(x, y)\n"
        )
        self.assertEqual(codes(issues), {"DW501", "DW108"})
        self.assertFalse(any(f.confirmed for f in issues))

    def test_test_and_assertion_removal(self):
        prior = "def test_a(): assert ok()\ndef test_b(): assert check()\n"
        result = inspect({"test_mod.py": prior}, {"test_mod.py": "def test_a(): ok()\n"})
        self.assertEqual(codes(result.findings), {"DW401", "DW402"})
        self.assertEqual(result.metrics["tests"]["delta"], -1)
        self.assertIsNone(result.metrics["coverage"]["delta"])

    def test_skip_decorator(self):
        issues = introduced(
            "@pytest.mark.skip\ndef test_skip(): assert False\n", "tests/test_skip.py"
        )
        self.assertIn("DW403", codes(issues))

    def test_comprehensions_are_reads(self):
        source = "def build(rows):\n    key = 3\n    return [row[key] for row in rows]\n"
        self.assertNotIn("DW201", codes(introduced(source)))

    def test_per_parent_and_small_bounded_loops_are_quiet(self):
        for inner in ("parent.children", "range(2)", "(1, 2)", "parent"):
            source = f"for parent in tree:\n    for child in {inner}:\n        visit(child)\n"
            self.assertNotIn("DW501", codes(introduced(source)))

    def test_allow_side_effect_in_dictionary_return(self):
        source = 'def save(x): return {"ok": True, "value": db.insert(x)}'
        self.assertNotIn("DW105", codes(introduced(source)))

    def test_aliased_parent_and_small_constant_iteration(self):
        source = """FIELDS = ("name", "value")
for key in catalog:
    obj = catalog[key]
    for child in obj.children:
        visit(child)
    for field in FIELDS:
        use(field)
"""
        self.assertNotIn("DW501", codes(introduced(source)))

    def test_cross_file_receiver_and_alias(self):
        source = (
            "from .gateway import Client as Service\nobj = Service()\nobj.charge()\nobj.missing()\n"
        )
        issues = introduced(
            source,
            "src/main.py",
            **{"src/gateway.py": "class Client:\n    def charge(self): return 1\n"},
        )
        self.assertEqual([(f.rule, f.line) for f in issues], [("DW104", 4)])

    def test_deleted_imported_method_detected_at_unchanged_caller(self):
        old = {
            "client.py": "class Client:\n    def send(self): return 1\n",
            "main.py": "from client import Client\nClient().send()\n",
        }
        new = old | {"client.py": "class Client:\n    def save(self): return 1\n"}
        self.assertTrue(
            any(f.rule == "DW104" and f.path == "main.py" for f in inspect(old, new).introduced())
        )

    def test_unknown_context_is_not_a_resolved_import(self):
        old = {"api.py": "abc=1\n", "use.py": "from api import missing\n"}
        report = inspect(old, old | {"api.py": "def invalid(:"})
        self.assertFalse([f for f in report.findings if f.status == "resolved"])
