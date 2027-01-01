# Dependency and license review

Audit date 2027-01-01 · Diffwisp 0.1.0 · [project license](LICENSE)

The scanner uses three pinned runtime distributions. The Diffwisp wheel declares them as dependencies. Their native binaries are installed separately by pip. The packaged browser script is compiled from [our TypeScript source](web/report.ts), uses platform APIs and contains no third-party runtime, font, icon set, CDN script or tracking pixel.

## Runtime

| Package | Pinned version | License evidence | Role |
| --- | --- | --- | --- |
| [tree-sitter](https://pypi.org/project/tree-sitter/0.27.0/) | 0.27.0 | MIT · [Python bindings](https://github.com/tree-sitter/py-tree-sitter/blob/master/LICENSE) · [Tree-sitter core](https://github.com/tree-sitter/tree-sitter/blob/master/LICENSE) | Parser runtime and Python API |
| [tree-sitter-javascript](https://pypi.org/project/tree-sitter-javascript/0.25.0/) | 0.25.0 | MIT · [grammar license](https://github.com/tree-sitter/tree-sitter-javascript/blob/master/LICENSE) | JavaScript and JSX |
| [tree-sitter-typescript](https://pypi.org/project/tree-sitter-typescript/0.23.2/) | 0.23.2 | MIT · [grammar license](https://github.com/tree-sitter/tree-sitter-typescript/blob/master/LICENSE) | TypeScript and TSX |

The audit checked the installed wheel license text and `Requires-Dist` metadata. These pins have no additional required Python packages without extras. Upstream optional build, documentation, testing and core extras are not requested. The verification script fails for a new required dependency, a version drift, changed license bytes or an unmatched lock.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
python tools/verify_licenses.py
python -m pip check
```

[requirements.lock](requirements.lock) records SHA-256 digests from the three PyPI release manifests for non-yanked wheels. [tools/lock.py](tools/lock.py) refreshes this file over the network for maintainers. Review the sources and individual license notices before changing the constants in [tools/verify_licenses.py](tools/verify_licenses.py). Ordinary scans do not refresh the lock.

## Build, checks and external programs

| Component | License | Boundary |
| --- | --- | --- |
| [CPython](https://docs.python.org/3/license.html) | PSF-2.0 and bundled notices | User-supplied Python 3.11+. Uses standard library AST, symbol tables, SQLite, XML and HTTP modules. |
| [SQLite](https://sqlite.org/copyright.html) | Public domain | Provided by the Python runtime. The local summary ledger is optional. |
| [Git](https://git-scm.com/about/free-and-open-source) | GPL-2.0 | Separate command-line program, invoked through subprocess. No Git executable or library shipped. |
| [setuptools 84.2.1](https://pypi.org/project/setuptools/84.2.1/) | MIT | PEP 517 build backend. |
| [TypeScript 5.9.3](https://github.com/microsoft/TypeScript/blob/v5.9.3/LICENSE.txt) | Apache-2.0 | Development compiler only. [web/package-lock.json](web/package-lock.json) records the npm archive integrity, with no transitive packages. |
| [Node.js](https://github.com/nodejs/node/blob/main/LICENSE) and [npm CLI](https://github.com/npm/cli/blob/latest/LICENSE) | MIT and Artistic-2.0 respectively, with upstream component notices | External development tools for rebuilding the browser script. No Node requirement for users. |
| [Ruff 0.17.8](https://pypi.org/project/ruff/0.17.8/) | MIT | Development linting and formatting. |
| [actions/checkout](https://github.com/actions/checkout/blob/3d3c42e5aac5ba805825da76410c181273ba90b1/LICENSE), [actions/setup-python](https://github.com/actions/setup-python/blob/6d4fd22b20465ccc0f7354476588e8df7c9ca0e0/LICENSE), [actions/setup-node](https://github.com/actions/setup-node/blob/8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce/LICENSE) | MIT, with upstream third-party notices | Referenced by full SHA in Actions. Their contents remain in their own repositories. |

Local release verification also used PyYAML 6.0.5, jsonschema 4.26.0, jsonschema-specifications 2025.9.1, referencing 0.37.0, rpds-py 2026.12.2, attrs 26.2.0 (MIT) and typing_extensions 4.16.0 (PSF-2.0), as identified by the installed distribution metadata. None is required by the package or its unit tests. SARIF is checked against the [2.1.0 schema](https://json.schemastore.org/sarif-2.1.0.json). No schema file is vendored.

Third-party plugins are user-selected executable programs and are not part of this audit. Review them separately before use.

## MIT notices from the installed parser distributions

- tree-sitter — Copyright (c) 2019 Max Brunsfeld, GitHub
- tree-sitter-javascript — Copyright (c) 2014 Max Brunsfeld
- tree-sitter-typescript — Copyright (c) 2017 Max Brunsfeld

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
