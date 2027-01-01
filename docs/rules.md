# Rule catalog

[Usage](usage.md) · [Scoring](scoring.md) · [Policy example](../examples/policy.toml) · [Source catalog](../diffwisp/rules.py)

Run `diffwisp rules` for the installed list. The cost is the maximum raw deduction per occurrence under the default policy. The **Evidence** column distinguishes directly observed facts (**fact**) from review candidates (a heuristic confidence from 0 to 1). Confidence describes the rule's match, never the probability of a production incident. Even an empty handler can be deliberate. The tool cannot identify whether an AI wrote a line.

## Correctness · 30

| ID | Severity | Cost | Evidence | Trigger and important limits |
| --- | --- | ---: | --- | --- |
| DW101 | error | 18 | fact / .97 | Python's parser, symbol table or compiler rejected a file. A Tree-sitter error on JS/TS may instead reflect a dialect mismatch. Check the interpreter version. |
| DW102 | error | 10 | .92–.95 | A relative Python import, local package path or relative JS/TS specifier could not resolve in the snapshot. Bundlers and generators can add files. |
| DW103 | warning | 8 | .76–.84 | A non-local import has no corresponding direct dependency in the nearest known manifest. Includes common distribution aliases. A package may be hoisted, vendored or supplied by the host. |
| DW104 | error | 12 | .88–.93 | A method is absent on an identifiable local class or imported named class. Only simple receiver assignments and calls are tracked. Review inheritance, injection and runtime patching. |
| DW105 | error | 12 | .86 | An operation-like function such as `save` or `validate` has a single success return. A protocol default or a feature switch may allow this. |
| DW106 | warning | 9 | .78 | A public Python or exported JS/TS function or method disappears from the changed scope. Name counts suppress many moves. Check renames and re-exports. |
| DW107 | error | 9 | .92 | An imported name is missing from a statically inspectable local module. Dynamic exports and re-exports can obscure names. |
| DW108 | warning | 7 | .70 | A simple comparison uses the same identifier on both sides. Self-comparison is sometimes used to test for NaN. |
| DW109 | error | 10 | .90 | An explicitly supplied installation directory has no entry for an import. Other search paths, loaders or editable installs can still make it work. |

There is no external package-registry lookup. These rules distinguish a missing **local target**, a missing **declaration** and a missing **inventory entry**. Neither a missing declaration nor an empty inventory proves a dependency name is fictitious.

## Maintainability · 20

| ID | Severity | Cost | Evidence | Trigger and important limits |
| --- | --- | ---: | --- | --- |
| DW201 | warning | 3 | .91–.95 | A function-local binding appears unread. Python consults the symbol table and closure reads. JS/TS checks identifier occurrences conservatively, so shadowed uses can hide issues. |
| DW202 | warning | 5 | .92 | Two substantial bodies share a normalized representation. Excludes short bodies and test paths. Identifier and literal differences can prevent a match. |
| DW203 | warning | 5 | fact | A named function has an empty body, `pass` or ellipsis after removing docstrings. Common abstract Python interfaces, stubs and JS constructors are exempt. |
| DW204 | info | 1 | fact | A source comment contains TODO, FIXME, HACK or XXX. The marker alone says nothing about urgency. |
| DW205 | info | 3 | .83 | Additions plus deletions reach `churn` (default 80) and the file's normalized syntax matches. Formatting, comments and directives can matter. |
| DW206 | warning | 4 | fact | A function's structural complexity exceeds `complexity` (default 12). The rule measures structure, without predicting defects. |

## Reliability · 20

| ID | Severity | Cost | Evidence | Trigger and important limits |
| --- | --- | ---: | --- | --- |
| DW301 | warning | 8 | fact | The sole body uses a recognized placeholder such as `raise NotImplementedError`, a TODO return or an explicit unimplemented throw. Verify intent. |
| DW302 | error | 9 | fact | A Python exception handler or JS catch block has no effective handling or rethrow. A deliberately ignored exception still warrants review. |
| DW303 | warning | 5 | .62–.63 | Selected network, file or subprocess calls have no recognized local failure boundary. A caller may own that boundary. |
| DW304 | warning | 4 | .80 | An environment-like name is assigned a literal URL, address, port or credential-like value. The evidence omits the value. Defaults and fixtures may be legitimate. |
| DW305 | error | 10 | fact / .88–.95 | Duplicate JSON keys, duplicate TOML declarations, merge markers or differences between npm manifest and lock root are observable. Simple YAML, repeated INI-style assignments and contradictory exact requirement pins need review. |
| DW306 | error | 10 | fact | A standard JSON or TOML parser rejected the input. Some common JSON-with-comments filenames are treated as unassessed on parse failure. |
| DW307 | error | 10 | .93 | An implemented function with a matching name changes to an empty body, placeholder or constant success. Verify replacement behavior and tests. |

## Test integrity · 15

| ID | Severity | Cost | Evidence | Trigger and important limits |
| --- | --- | ---: | --- | --- |
| DW401 | warning | 7 | .70 / .94 | A test file or a named test disappears. Locations refer to the previous snapshot. Look for equivalent replacement tests before restoring it. |
| DW402 | warning | 5 | .88–.96 | A matching test loses all recognized assertions. Custom helpers and fixtures can still assert. |
| DW403 | warning | 5 | fact / .82 | A JS/TS test is marked `skip` or `todo`, or a Python test has a skip or expected-failure decorator. A conditional decorator can leave a test active. |
| DW404 | warning | 5 | .90 | The two user-supplied line coverage measurements decline. The tool cannot establish their comparability. The location is a metric. |

## Performance · 10

| ID | Severity | Cost | Evidence | Trigger and important limits |
| --- | --- | ---: | --- | --- |
| DW501 | info | 3 | .60 | Nested iteration may rescan an independent collection. Bounded input or parent/child iteration can be cheap. Benchmark representative data. |
| DW502 | warning | 6 | .90–.93 | A recognized synchronous call such as `time.sleep`, `requests.get` or `fs.readFileSync` appears in async code. Verify actual blocking in the intended runtime. |

## Documentation · 5

| ID | Severity | Cost | Evidence | Trigger and important limits |
| --- | --- | ---: | --- | --- |
| DW601 | warning | 3 | .72 / .95 | A documented literal HTTP route cannot be found among scanned declarations, or a Python docstring's Sphinx-style parameter is absent from the signature. Mounted prefixes, generated routes and partial context can affect the result. |

## Scope and interpretation

- `.py` and `.pyi` use the running Python interpreter. JS, JSX, MJS, CJS, TS, TSX, MTS and CTS use the pinned grammars. No project code is imported. Type-checkers and runtimes cover additional errors.
- Manifest checks cover `pyproject.toml`, `requirements*.txt` and `package.json`, with a consistency check against `package-lock.json`. Configuration checks also cover JSON, TOML, common key-value files, sample env files and plain YAML mappings. YAML checks are intentionally limited to straightforward block keys. No full YAML validation is performed.
- Test conventions include `tests/`, `test/`, `__tests__/`, `spec/`, `test_*.py`, `*_test.py`, `*.spec.*` and `*.test.*`. Counts reflect recognized definitions and calls. A parametrized test can represent multiple executed cases.
- Route checks compare literal declarations to Markdown, MDX and reStructuredText references. Unsupported text files have a diff only. Native binaries, submodules, symlinks, Git LFS pointers, non-UTF-8 files and oversized inputs are identified as skipped.
- Default budgets are 400 changed paths after configured exclusions, 250 contextual paths, 512,000 bytes per input, 24 MB of text per side, 600 preview rows per file and 15,000 per review. Individual rows are clipped at 800 characters. When the product of the two line counts exceeds 120 million, the line diff is omitted and `counts_available` is false. Missing previews do not imply a file is unchanged.
- File previews use a bounded line matcher and may differ from Git's hunk choices. The engine reports added and deleted lines for a replacement. Review warnings and each file's `skipped` reason before enforcing a gate.
