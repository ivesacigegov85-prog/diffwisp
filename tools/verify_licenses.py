"""Check installed runtime versions, exact MIT license texts and direct dependencies offline."""

import hashlib
import importlib.metadata as meta
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Digest of the reviewed upstream LICENSE file with LF endings.
REVIEWED = {
    "tree-sitter==0.27.0": "1af0790543fffac99dd3bd290bf83ca963f4f8029065eb6f35638f4df863ae8e",
    "tree-sitter-javascript==0.25.0": "2e0110e07abef7c2548b26ec9d6969775617ca539a0dc8dbeeb14d6452c711d1",
    "tree-sitter-typescript==0.23.2": "49bf33cf78ef5897e4e161ce1517df7de1ae5042a65b6bcfd44401e0fc606559",
}


def check(pin, expected):
    name, version = pin.split("==")
    package = meta.distribution(name)
    if package.version != version:
        raise SystemExit(f"Expected {pin}, installed {package.version}.")
    for requirement in package.requires or ():
        if not re.search(r""";\s*extra\s*==\s*['"]""", requirement):
            raise SystemExit(f"Review new transitive dependency: {requirement}")
    for path in package.files or ():
        if path.parts[0].endswith(".dist-info") and path.name == "LICENSE":
            data = package.locate_file(path).read_bytes().replace(b"\r\n", b"\n")
            if hashlib.sha256(data).hexdigest() == expected and b"MIT License" in data:
                print(f"{pin}  MIT  {expected[:12]}")
                return
    raise SystemExit(f"Review changed or missing MIT license text for {pin}.")


def main():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))
    if set(project["project"]["dependencies"]) != REVIEWED.keys():
        raise SystemExit("Runtime dependency set changed. Audit licenses before updating REVIEWED.")
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    if set(re.findall(r"^([\w.-]+==[\d.]+)", lock, re.M)) != REVIEWED.keys():
        raise SystemExit("The wheel lock does not match the reviewed runtime.")
    for pin, expected in REVIEWED.items():
        check(pin, expected)


if __name__ == "__main__":
    main()
