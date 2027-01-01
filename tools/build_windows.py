"""Build a portable Windows x64 folder from a Diffwisp wheel and audited archives.

No Python installer, elevated access, registry edits or system-wide PATH changes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
RUNTIME = "python-3.14.11-embed-amd64.zip"
LOCK = TOOLS / "windows.lock.json"


def inputs(cache: Path, offline: bool):
    cache.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, info in json.loads(LOCK.read_bytes()).items():
        path = cache / name
        if not path.exists() and not offline:
            try:
                with urllib.request.urlopen(info["url"], timeout=60) as response:
                    data = response.read(32_000_001)
            except OSError as exc:
                raise SystemExit(f"Download failed for {name}: {exc}") from exc
        elif path.is_file():
            data = path.read_bytes()
        else:
            raise SystemExit(f"Missing cached input: {name}")
        if hashlib.sha256(data).hexdigest() != info["sha256"]:
            raise SystemExit(f"Unexpected checksum for {name}")
        if not path.exists():
            path.write_bytes(data)
        files[name] = path
    return files


def wheels(cache, folder, offline):
    command = [
        sys.executable,
        "-I",
        "-m",
        "pip",
        "download",
        "--disable-pip-version-check",
        "--no-deps",
        "--only-binary=:all:",
        "--require-hashes",
        "-r",
        str(ROOT / "requirements.lock"),
        "--platform",
        "win_amd64",
        "--implementation",
        "cp",
        "--abi",
        "cp314",
        "--python-version",
        "3.14",
        "--dest",
        str(folder),
        "--find-links",
        str(cache),
    ]
    if offline:
        command.append("--no-index")
    try:
        subprocess.run(command, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Cannot collect locked Windows wheels: {exc}") from exc
    result = sorted(folder.glob("*.whl"))
    if len(result) != 3:
        raise SystemExit("Review the changed set of runtime wheels.")
    for file in result:
        target = cache / file.name
        if not target.exists():
            target.write_bytes(file.read_bytes())
    return result


def _add(archive, name, data):
    path = PurePosixPath(name)
    if (
        path.as_posix() != name
        or path.is_absolute()
        or ".." in path.parts
        or ":" in name
        or "\\" in name
    ):
        raise ValueError(f"Unexpected path in input archive: {name}")
    filename = "Diffwisp/" + path.as_posix()
    if filename in archive.namelist():
        raise ValueError(f"Duplicate output path: {filename}")
    info = zipfile.ZipInfo(filename)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data)


def _archive(archive, source, prefix):
    with zipfile.ZipFile(source) as original:
        for entry in sorted(original.infolist(), key=lambda item: item.filename):
            if entry.is_dir():
                continue
            if entry.filename.endswith(".data") or ".data/" in entry.filename:
                raise ValueError("Only flat wheels are supported.")
            data = original.read(entry)
            if prefix == "runtime/" and entry.filename == "python314._pth":
                # Resolve only the embedded standard library, the runtime and app.
                data = b"python314.zip\r\n.\r\napp\r\n"
            _add(archive, prefix + entry.filename, data)


def build(target, app, dependencies, sources):
    with zipfile.ZipFile(target, "w") as out:
        _archive(out, sources[RUNTIME], "runtime/")
        for package in [app, *dependencies]:
            _archive(out, package, "runtime/app/")
        for name, path in sorted(sources.items()):
            if name != RUNTIME:
                _add(out, "notices/" + name, path.read_bytes())
        _add(out, "notices/windows.lock.json", LOCK.read_bytes())
        for path in sorted((TOOLS / "windows").iterdir()):
            if path.suffix not in {".cmd", ".txt"}:
                continue
            data = path.read_text(encoding="utf-8").replace("\n", "\r\n").encode("utf-8")
            _add(out, path.name, data)
        for name in (
            "LICENSE",
            "THIRD_PARTY.md",
            "SECURITY.md",
            "docs/windows.md",
            "examples/policy.toml",
            "examples/review.html",
        ):
            _add(out, name, (ROOT / name).read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "dist" / "windows-cache")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--offline", action="store_true", help="use only cached inputs")
    args = parser.parse_args()
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    app = args.dist / f"diffwisp-{version}-py3-none-any.whl"
    if not app.is_file():
        raise SystemExit(f"Build the Diffwisp wheel first. Missing {app}")
    sources = inputs(args.cache, args.offline)
    target = args.dist / f"diffwisp-{version}-windows-x64.zip"
    with tempfile.TemporaryDirectory(dir=args.dist) as root:
        folder = Path(root)
        dependencies = wheels(args.cache, folder, args.offline)
        temporary = folder / target.name
        build(temporary, app, dependencies, sources)
        temporary.replace(target)
    print(hashlib.sha256(target.read_bytes()).hexdigest(), target.name)


if __name__ == "__main__":
    main()
