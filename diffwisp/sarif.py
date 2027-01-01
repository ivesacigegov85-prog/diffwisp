"""SARIF 2.1.0 for current findings. Deleted locations remain explicitly historical."""

from collections import defaultdict
from urllib.parse import quote

from .model import Report

LEVEL = {"error": "error", "warning": "warning", "info": "note"}


def sarif(report: Report) -> dict:
    rules, items = {}, []
    copies = defaultdict(int)
    for f in report.findings:
        if f.status in {"resolved", "unverified"}:
            continue
        rules.setdefault(
            f.rule,
            {
                "id": f.rule,
                "shortDescription": {"text": f.title},
                "fullDescription": {"text": f.title + ". " + f.fix},
                "help": {"text": f.fix + " " + f.acceptance},
                "defaultConfiguration": {"level": LEVEL[f.severity]},
                "properties": {"tags": ["quality", f.category]},
            },
        )
        copies[f.fingerprint] += 1
        where = f"Removed at {f.path}:{f.line}. " if f.side == "before" else ""
        qualifier = (
            "Confirmed observation"
            if f.confirmed
            else f"Review required, confidence {f.confidence:.0%}"
        )
        item = {
            "ruleId": f.rule,
            "level": LEVEL[f.severity],
            "message": {"text": f"{f.title}. {where}{f.evidence} {qualifier}. {f.fix}"},
            "baselineState": "new" if f.status == "new" else "unchanged",
            "partialFingerprints": {"diffwisp/v1": f"{f.fingerprint}-{copies[f.fingerprint]}"},
            "properties": {
                "confidence": f.confidence,
                "confirmed": f.confirmed,
                "side": f.side,
                "deduction": f.deduction,
            },
        }
        if f.side == "after":
            item["locations"] = [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": quote(f.path, safe="/")},
                        "region": {"startLine": f.line},
                    }
                }
            ]
        elif f.side == "before":
            item["properties"]["previousLocation"] = {"path": f.path, "line": f.line}
        items.append(item)
    return {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "Diffwisp",
                        "version": report.version,
                        "informationUri": "https://github.com/ivesacigegov85-prog/diffwisp",
                        "rules": list(rules.values()),
                    }
                },
                "results": items,
                "properties": {"mode": report.mode, "warnings": report.warnings},
            }
        ],
    }
