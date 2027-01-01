"""All renderers consume one report. Rendering has no I/O beyond packaged assets."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from collections import Counter
from importlib.resources import files

from .diff import clean
from .model import Report, ReviewError
from .plugins import Registry
from .prompt import HEADER, HEADER_ZH, block, inline, prompt
from .sarif import sarif
from .zh import GUIDANCE, LABELS, label, localize

NA = "Unassessed"


def value(n, suffix="", signed=False, *, zh=False):
    if n is None:
        return "未评估" if zh else NA
    sign = "+" if signed and n > 0 else ""
    return f"{sign}{n:g}{suffix}"


def md(text):
    plain = html.escape(inline(str(text)), quote=False)
    return re.sub(r"([\\`*_\[\](){}|#!~])", r"\\\1", plain)


def short(ref):
    return ref[:9] if re.fullmatch("[a-f0-9]{40,64}", ref) else ref


def location(f, zh=False):
    if f.side == "metric":
        return "覆盖率报告" if zh else "coverage reports"
    suffix = ("（修改前）" if zh else " (before)") if f.side == "before" else ""
    return f"{f.path}:{f.line}{suffix}"


def summary(report, zh=False):
    counts = Counter(f.status for f in report.findings)
    scores = report.scores
    base, head = short(report.base), short(report.head)
    num = len(report.changes)
    confirmed = len(report.introduced(True))
    a, b = scores["before"], scores["after"]
    if zh:
        return [
            f"Diffwisp · {report.repository} · {label(report.mode)}",
            f"{label(base)} → {label(head)}  ·  {num} 个变更文件",
            f"质量分　{value(a['total'], zh=True)} → {value(b['total'], zh=True)}  "
            f"（修改后已评估权重 {b['assessed_weight']}/100）",
            f"新增 {counts['new']} 项（已确认 {confirmed} 项）  ·  已有 {counts['existing']} 项"
            f"  ·  已解决 {counts['resolved']} 项  ·  无法复核 {counts['unverified']} 项",
        ]
    return [
        f"Diffwisp · {report.repository} · {report.mode}",
        f"{base} → {head}  ·  {num} changed file{'s' if num != 1 else ''}",
        f"Quality: {value(a['total'])} → {value(b['total'])}  "
        f"({b['assessed_weight']}/100 weight assessed after)",
        f"{counts['new']} new ({confirmed} confirmed)  ·  "
        f"{counts['existing']} existing  ·  {counts['resolved']} resolved  ·  "
        f"{counts['unverified']} unverified",
    ]


def _descriptor(f, zh, github=False):
    if zh:
        certainty = "已确认" if f.confirmed else f"待复核 {f.confidence:.0%}"
        fields = [label(f.status), label(f.severity), certainty]
    else:
        certainty = "confirmed" if f.confirmed else f"review {f.confidence:.0%}"
        fields = [f.status, f.severity, certainty]
    return " · ".join(fields[1:] if github else fields)


def text_report(report, *, zh=False):
    lines = summary(report, zh)
    for finding in report.findings:
        f = localize(finding) if zh else finding
        lines.extend(
            [
                "",
                f"{f.rule} [{_descriptor(f, zh)}] {location(f, zh)}",
                f"  {f.title} · {f.evidence}",
                f"  {f.fix}",
            ]
        )
    if not report.changes:
        lines.append("本次对比没有文件变化。" if zh else "No changes in this comparison.")
    lines += ["", *("! " + msg for msg in report.warnings)]
    return "\n".join(clean(line) for line in lines).rstrip() + "\n"


def _metric_table(report, zh):
    lines = [
        "| 指标 | 修改前 | 修改后 | 变化 |" if zh else "| Metric | Before | After | Change |",
        "| --- | ---: | ---: | ---: |",
    ]
    scores = report.scores
    rows = [
        (
            "Quality / 100",
            "质量分 / 100",
            scores["before"]["total"],
            scores["after"]["total"],
            scores["delta"],
            False,
        )
    ]
    for key, en, cn in (
        ("complexity", "Branch complexity", "分支复杂度"),
        ("tests", "Test cases", "测试用例"),
        ("dependencies", "Direct dependencies", "直接依赖"),
        ("coverage", "Line coverage", "行覆盖率"),
    ):
        m = report.metrics[key]
        rows.append((en, cn, m["before"], m["after"], m["delta"], key == "coverage"))
    for en, cn, before, after, delta, percent in rows:
        suffix = "%" if percent else ""
        unit = (" 个百分点" if zh else " pp") if percent else ""
        lines.append(
            f"| {cn if zh else en} | {value(before, suffix, zh=zh)} | {value(after, suffix, zh=zh)} "
            f"| {value(delta, unit, True, zh=zh)} |"
        )
    return lines


def _change_table(report, zh):
    lines = [
        "## 变更" if zh else "## Changes",
        "",
        "| 文件 | 状态 | 行数 | 范围 |" if zh else "| File | Status | Lines | Scope |",
        "| --- | --- | --- | --- |",
    ]
    for change in report.changes:
        name = change.path
        if change.kind == "renamed":
            name = f"{change.old_path} → {change.path}"
        count = f"+{change.additions} / −{change.deletions}" if change.counts_available else "—"
        kind = label(change.kind) if zh else change.kind
        lines.append(f"| {md(name)} | {kind} | {count} | {md(change.skipped or change.language)} |")
    return lines


def _scorecard(before, after, zh):
    lines = [
        "",
        "## 评分明细" if zh else "## Scorecard",
        "",
        "| 维度 | 权重 | 修改前 | 修改后 |" if zh else "| Dimension | Weight | Before | After |",
        "| --- | ---: | ---: | ---: |",
    ]
    for name, dim in after["categories"].items():
        prev = before["categories"][name]
        category = label(name) if zh else name.title()
        lines.append(
            f"| {category} | {dim['weight']} | {value(prev['earned'], zh=zh)} | {value(dim['earned'], zh=zh)} |"
        )
    return lines


def _finding_title(github, zh):
    if zh:
        return "### 新增问题" if github else "## 问题"
    return "### New findings" if github else "## Findings"


def _findings(report, github, zh):
    items = report.introduced() if github else report.findings
    lines = ["", _finding_title(github, zh), ""]
    if not items:
        lines.append("已评估范围内没有相关发现。" if zh else "No findings in the assessed scope.")
    for finding in items[:12] if github else items:
        f = localize(finding) if zh else finding
        lines += [
            f"- **{f.rule} · {md(f.title)}** — {md(location(f, zh))} · {_descriptor(f, zh, github)} · −{f.deduction:g}",
            f"  - {md(f.evidence)}",
        ]
        if not github:
            acceptance = "验收条件　" if zh else "Acceptance: "
            lines += [f"  - {md(f.fix)}", f"  - {acceptance}{md(f.acceptance)}"]
    if github and len(items) > 12:
        count = len(items) - 12
        lines += [
            "",
            f"另有 {count} 个新增问题，请查阅完整报告。"
            if zh
            else f"{count} more new finding(s) in the full report.",
        ]
    return lines


def _deductions(report, zh):
    lines = []
    for side in ("before", "after"):
        heading = "扣分明细 · " + label(side) if zh else "Deductions · " + side
        lines.extend(["", "### " + heading, ""])
        deductions = [
            d for dim in report.scores[side]["categories"].values() for d in dim["deductions"]
        ]
        if not deductions:
            lines.append("已评估范围内没有扣分。" if zh else "No deductions in the assessed scope.")
        for d in deductions:
            reason = d.get("reason_zh") if zh else ""
            limited = d["capped"]
            note = ("，已封顶" if zh else ", capped") if limited else ""
            lines.append(
                f"- {d['rule']} · {md(d['path'])}:{d['line']} · −{d['deducted']:g} "
                f"({d['cost']} × {d['confidence']:.0%}{note}) · {md(reason or d['reason'])}"
            )
    return lines


def _heading(report, github, zh):
    counts = summary(report, zh)
    title = (
        "## Diffwisp" if github else ("# Diffwisp 变更审查" if zh else "# Diffwisp change review")
    )
    mode = label(report.mode) if zh else report.mode
    lines = [
        title,
        "",
        f"**{md(report.repository)}** · {md(mode)} · {md(counts[1])}",
        "",
        md(counts[3]),
        "",
        *_metric_table(report, zh),
        "",
    ]
    if report.mode == "example":
        lines.extend(
            [
                "> 这是模拟项目，覆盖率和源文件仅供演示。"
                if zh
                else "> Synthetic demo. Coverage and source files are illustrative.",
                "",
            ]
        )
    if not report.changes:
        lines.extend(["本次对比没有文件变化。" if zh else "No changes in this comparison.", ""])
    before, after = report.scores["before"], report.scores["after"]
    weights = f"{before['assessed_weight']}/100 → {after['assessed_weight']}/100"
    lines.append(
        f"已评估权重为 {weights}。总分按已评估维度的权重归一化。"
        if zh
        else f"Assessed weight: {weights}. Scores are normalized over assessed dimensions."
    )
    if report.warnings:
        lines += ["", *("> " + md(w) for w in report.warnings)]
    return lines


def markdown(report: Report, *, github=False, zh=False):
    lines = _heading(report, github, zh)
    if not github:
        lines += _scorecard(report.scores["before"], report.scores["after"], zh)
    lines += _findings(report, github, zh)
    if not github:
        lines.extend(["", *_change_table(report, zh), *_deductions(report, zh)])
        lines += [
            "",
            "## 修复提示词 · 已确认的新增问题"
            if zh
            else "## Fix prompt · confirmed new observations",
            "",
            *("    " + line if line else "" for line in prompt(report, zh=zh).splitlines()),
        ]
    result = "\n".join(lines).rstrip() + "\n"
    if github and len(result.encode()) > 60000:
        note = "摘要已截短，请查看完整报告。" if zh else "Summary limited. Open the full report."
        result = (
            result.encode()[:59000].decode(errors="ignore").rsplit("\n", 1)[0] + f"\n\n_{note}_\n"
        )
    return result


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n"


def _asset(name):
    return files("diffwisp").joinpath("assets", name).read_text(encoding="utf-8")


def _sha(content):
    return base64.b64encode(hashlib.sha256(content.encode()).digest()).decode()


def html_report(report: Report, *, live: str = "", language="en"):
    """No remote assets. The CSP permits only the bundled script and an optional local rescan."""

    def blocks(zh):
        return [
            block(f, zh=zh) if f.status == "new" and f.confirmed else "" for f in report.findings
        ]

    payload = {
        "report": report.to_dict(),
        "live": live,
        "language": language,
        "markdown": markdown(report),
        "summary": markdown(report, github=True),
        "sarif": sarif(report),
        "intro": HEADER,
        "tasks": blocks(False),
        "zh": {
            "guidance": {f.rule: GUIDANCE[f.rule] for f in report.findings if f.rule in GUIDANCE},
            "labels": LABELS,
            "markdown": markdown(report, zh=True),
            "summary": markdown(report, github=True, zh=True),
            "intro": HEADER_ZH,
            "tasks": blocks(True),
        },
    }
    data = (
        json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )
    script = _asset("report.js")
    replacements = {
        "CSS": _asset("report.css"),
        "JS": script,
        "HASH": _sha(script),
        "LIVE": "'self'" if live else "'none'",
        "DATA": data,
        "TITLE": html.escape(report.repository),
        "LANG": language,
        "FALLBACK": html.escape(text_report(report, zh=language == "zh")),
    }
    return re.sub(r"@@([A-Z]+)@@", lambda match: replacements[match[1]], _asset("report.html"))


def render(report: Report, kind: str, registry: Registry | None = None, *, language="en") -> str:
    zh = language == "zh"
    builtins = {
        "text": lambda r: text_report(r, zh=zh),
        "markdown": lambda r: markdown(r, zh=zh),
        "github": lambda r: markdown(r, github=True, zh=zh),
        "json": lambda r: _dump(r.to_dict()),
        "sarif": lambda r: _dump(sarif(r)),
        "prompt": lambda r: prompt(r, zh=zh),
        "html": lambda r: html_report(r, language=language),
    }
    if kind in builtins:
        return builtins[kind](report)
    if registry and kind in registry.reporters:
        try:
            output = registry.reporters[kind](report)
            if not isinstance(output, str):
                raise ValueError("reporters must return text")
            return output
        except Exception as exc:
            raise ReviewError(f"Reporter {kind} failed: {exc}") from exc
    raise ReviewError(f"Unknown format {kind!r}. Use {', '.join(builtins)} or load a reporter.")
