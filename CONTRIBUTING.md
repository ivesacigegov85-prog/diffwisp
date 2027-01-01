# Contributing to Diffwisp

Small examples of false positives, missed regressions and confusing reports are especially helpful. English and Chinese issue descriptions are welcome. Please use synthetic or sanitized inputs. See [SECURITY.md](SECURITY.md) for sensitive reports.

## Development setup

Use Python 3.11+ and Git 2.36+ in a fresh virtual environment. Run these commands in a trusted checkout.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
python -m pip install --no-deps -e .
python -m pip install ruff==0.17.8
python tools/verify_licenses.py
python -m unittest discover -s tests -t .
python -m diffwisp demo --open
```

Use `python -X dev -W error -m unittest discover -s tests -t .`, `ruff check .` and `ruff format --check .` before submitting. The tests use local temporary repositories and synthetic inputs. They never require a model account or PR credentials.

## Viewer changes

Edit [web/report.ts](web/report.ts) and [the packaged CSS and shell](diffwisp/assets). Use Node 24 and npm for the TypeScript build.

```sh
cd web
npm ci --ignore-scripts
npm run build
cd ..
python tools/examples.py
```

Commit the generated `diffwisp/assets/report.js` and example reports with their sources. Open the HTML with no network access. Try narrow and desktop widths, light and dark themes, both languages, keyboard navigation, no findings and no score. Check that untrusted strings remain text.

## A new rule

1. Start with a pair of small inputs and an observable regression. Add a negative example or intentional exception. Decide how deletion, renaming and parse failure should behave.
2. For a project-specific policy, prefer a [plugin](docs/plugins.md). Built-ins need a stable ID, severity, category, point cost, evidence, action and acceptance criterion.
3. Distinguish observable facts from assumptions. Keep uncertain observations out of confirmed-only prompts. Never reproduce secret values in evidence.
4. Add English and Chinese evidence templates in `diffwisp/messages.py` and guidance in `diffwisp/zh.py`. Keep the same runtime values in both languages.
5. Update [the catalog](docs/rules.md), tests and example reports where relevant. Run the same comparison before and after the fix.

Review [the architecture](docs/architecture.md) before changing shared types or scoring. Preserve backwards-compatible fields within a schema major version. Document any changed interpretation. For a dependency update, audit every direct and transitive license, update [THIRD_PARTY.md](THIRD_PARTY.md), regenerate the wheel lock with `python tools/lock.py` and verify the installed notices. This command contacts PyPI.

## Pull requests

Describe the user-visible problem, the evidence and any uncertainty. Include the tests you ran and an example report if the UI changed. Avoid unrelated formatting or generated files. Contributions are distributed under the [MIT license](LICENSE).
