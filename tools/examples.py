"""Rebuild or verify the synthetic example reports without reading a checkout."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    from diffwisp.demo import demo
    from diffwisp.render import render

    report = demo()
    for kind, name, lang in (
        ("html", "review.html", "en"),
        ("markdown", "review.md", "en"),
        ("markdown", "review.zh-CN.md", "zh"),
    ):
        file = ROOT / "examples" / name
        data = render(report, kind, language=lang).encode("utf-8")
        if args.check:
            if not file.exists() or file.read_bytes() != data:
                raise SystemExit(f"{file.name} is stale. Run python tools/examples.py.")
        else:
            file.write_bytes(data)
        print(f"{file.name} · {len(data):,} bytes")


if __name__ == "__main__":
    main()
