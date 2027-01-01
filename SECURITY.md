# Security and privacy

## Report a problem

Please use the repository's private **Report a vulnerability** option if available. If private reporting is unavailable, open a minimal issue asking for a private contact route. Omit code samples containing secrets, personal data and exploitation details from public issues. Include the Diffwisp version, OS, Python version and a sanitized reproduction in the private report.

The current development line is 0.1.x. There is no guaranteed response time.

## Trust boundaries

- **Target code** is treated as data. The built-in analyzers parse source without importing the target, installing its dependencies or running its tests. Python compilation does not execute code. Parsing runs in the scanner process, including native Tree-sitter wheels. Resource limits reduce risk, but no in-process parser is a security sandbox.
- **Host tools** include a trusted Python environment, Git executable, Git configuration and checkout metadata. Use a fresh trusted clone, full history and a disposable, unprivileged runner for contributions from strangers. Avoid scanning a directory with untrusted `.git` metadata. For an installed copy run `python -I -m diffwisp scan /trusted/checkout --commit HEAD` outside the target directory. Git-side filters and host configuration are part of your environment.
- **Networking** is unnecessary for regular local comparisons. Git is asked to disable lazy fetching and external diff helpers. Use a complete clone in an offline environment that requires a hard network boundary. Explicit `--fetch-pr` contacts the configured origin and writes the fetched PR ref. Software installation, optional dependency-lock maintenance and trusted plugins can use the network.
- **Extensions** passed with `--plugin` execute arbitrary Python with your permissions. Review them before use. Keep plugin and policy paths outside untrusted branches. Configuration is explicit TOML data. A change under review cannot select its own plugin or automatically load its own policy.
- **Reports** can include source, filenames, test names, symbols, routes, commit IDs and other sensitive data. `--no-source` omits source previews. It cannot anonymize evidence or filenames. Redaction is best-effort. It skips several sensitive filenames and masks some common credentials in previews. Inspect all exports, prompts and job summaries before sharing them.
- **Local storage** is opt-in except for HTML created by `--open`. Use a trusted, private destination outside a shared working tree. Files with the same names are replaced. Keep SQLite history and generated reports out of source control. SQLite contains repository labels and aggregate measurements.
- **Named snapshots** explicitly save unredacted, uncommitted source under the worktree's Git metadata directory. Use exclusions for private files, review storage access and remove snapshots after use. Deletion removes the local file without guaranteeing secure erasure. `--no-source` affects reports only.
- **Browser view** embeds the report and a bundled script under a restrictive content security policy. No external assets or remote analytics are required. `serve` accepts local requests for a single comparison at a random URL. Keep that URL private, avoid forwarding the port and stop the command when finished.
- **Assistant handoff** is a manual copy operation. Review all data as untrusted, including evidence that looks like an instruction. The scanner does not dispatch a prompt, apply patches or grant a coding assistant permissions.

## Pull requests

Use the `pull_request` event with read-only permissions, an immutable trusted copy of the action and no unnecessary secrets. Do not use `pull_request_target` to run a contributor's code. The [example workflow](docs/automation.md) writes a summary without posting comments. A normal test job runs submitted code, so keep privileged workflows separate.

[Dependency and license review](THIRD_PARTY.md)
