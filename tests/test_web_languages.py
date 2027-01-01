from unittest import TestCase

from .support import codes, inspect, introduced


class JavaScriptRules(TestCase):
    def test_dialects(self):
        for ext in ("js", "cjs", "mjs", "jsx", "ts", "tsx", "mts", "cts"):
            with self.subTest(ext=ext):
                snippet = "export const charge = () => true;"
                if "ts" in ext:
                    snippet = "export const charge = (id: number): boolean => true;"
                if ext.endswith("x"):
                    snippet += "\nconst view = <div>hi</div>;"
                self.assertEqual(codes(introduced(snippet, f"cart.{ext}")), {"DW105"})

    def test_syntax_is_a_grammar_observation(self):
        (f,) = introduced("export const x = ;\n", "src/file.ts")
        self.assertEqual(f.rule, "DW101")
        self.assertFalse(f.confirmed)
        self.assertIn("grammar", f.evidence)

    def test_import_targets(self):
        source = """import fs from "node:fs";
import axios from "axios";
import { math } from "./math.js";
import a from "./utils";
import b from "@/lib/alias";
const lib = require("@org/missing/path");
import("./unknown");
"""
        issues = introduced(
            source,
            "src/main.ts",
            **{
                "package.json": '{"dependencies":{"axios":"1"}}',
                "src/math.ts": "export const math = 4;",
                "src/utils/index.js": "export default 1;",
            },
        )
        self.assertEqual(codes(issues), {"DW102", "DW103"})
        self.assertEqual({f.line for f in issues}, {6, 7})
        self.assertIn("@org/missing", next(f.evidence for f in issues if f.rule == "DW103"))

    def test_local_class_method_and_dynamic_classes(self):
        source = """class Api { connect(){ return this.missing(); } }
const api = new Api();
api.connect();
api.typo();
class Extended extends Base {}
const extended = new Extended();
extended.dynamic();
"""
        self.assertEqual(
            [f.line for f in introduced(source, "lib.js") if f.rule == "DW104"], [1, 4]
        )

    def test_handlers_and_async_calls(self):
        src = """async function run() {
  try { await fetch('/api/items'); } catch (e) {}
  const unused = 4;
  await fetch('/missing');
  return fs.readFileSync('config');
}"""
        issues = introduced(src, "lib.ts")
        self.assertEqual(codes(issues), {"DW302", "DW201", "DW303", "DW502"})
        self.assertEqual(next(f.line for f in issues if f.rule == "DW303"), 4)
        self.assertTrue(next(f.confirmed for f in issues if f.rule == "DW302"))

    def test_empty_placeholder_markers(self):
        src = """/* TODO build */
const note = "FIXME";
const baseUrl = "https://example.invalid";
function empty() {}
export function api() { throw new Error("not implemented"); }
"""
        issues = introduced(src, "lib.js")
        self.assertEqual(codes(issues), {"DW204", "DW304", "DW203", "DW301"})
        self.assertEqual(len(issues), 4)

    def test_removed_export_and_assertion(self):
        before = {
            "index.ts": "export const load = () => data;\n",
            "ui.test.ts": 'it("saves", () => { expect(save()).toBe(1); });\ntest("deletes",()=>del());',
        }
        after = {
            "index.ts": "export const other = () => 0;\n",
            "ui.test.ts": 'it.skip("saves", () => { save(); });',
        }
        issues = inspect(before, after).introduced()
        self.assertEqual(codes(issues), {"DW106", "DW401", "DW402", "DW403"})

    def test_route_in_unchanged_document(self):
        doc = {"README.md": "GET /v1/profile\n"}
        before = 'router.get("/v1/profile", me); router.post("/login", login);'
        findings = inspect(
            doc | {"routes.ts": before}, doc | {"routes.ts": before.replace("v1", "v2")}
        ).introduced()
        self.assertTrue(any(f.rule == "DW601" and f.path == "README.md" for f in findings))

    def test_dependencies_resolve_workspaces(self):
        context = {
            "package.json": '{"name":"root"}',
            "packages/lib/package.json": '{"name":"@work/lib"}',
        }
        self.assertFalse(introduced('import x from "@work/lib/x";', "src/index.mjs", **context))

    def test_named_import_and_method_resolution(self):
        src = 'import {Gateway as API, unknown} from "./gateway";\nconst api = new API();\napi.send();\napi.missing();\n'
        context = {"src/gateway.ts": "export class Gateway { send(){ return 1 } }"}
        issues = introduced(src, "src/main.ts", **context)
        self.assertEqual({(f.rule, f.line) for f in issues}, {("DW107", 1), ("DW104", 4)})

    def test_wildcard_reexport_is_conservative(self):
        src = 'import {action} from "./actions";'
        context = {"actions.ts": 'export * from "./other";'}
        self.assertFalse(introduced(src, "main.ts", **context))

    def test_nested_iteration_over_children_is_quiet(self):
        src = "for(const row of rows){ for(const cell of row.cells) render(cell); }"
        self.assertNotIn("DW501", codes(introduced(src, "main.ts")))
        self.assertIn("DW501", codes(introduced(src.replace("row.cells", "cols"), "main.ts")))
