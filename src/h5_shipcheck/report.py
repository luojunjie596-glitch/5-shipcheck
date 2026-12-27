"""Render a Report as text, JSON, or Markdown."""

from __future__ import annotations

import json

from .checks import Report

_ICON = {"error": "✗", "warn": "!", "info": "·"}


def render_text(report: Report) -> str:
    counts = report.counts()
    lines = [
        f"h5-shipcheck  {report.target}",
        f"files: {report.files}   size: {report.total_bytes / 1_000_000:.2f} MB   "
        f"score: {report.score}/100   "
        f"errors: {counts['error']}  warnings: {counts['warn']}  info: {counts['info']}",
        "",
    ]
    if not report.findings:
        lines.append("No findings. Ship it. 🚀")
    for f in report.findings:
        where = f"  ({f.file}:{f.line})" if f.file and f.line else (f"  ({f.file})" if f.file else "")
        lines.append(f"{_ICON[f.severity]} [{f.severity.upper()}] {f.rule}: {f.message}{where}")
        if f.hint:
            lines.append(f"    → {f.hint}")
    return "\n".join(lines) + "\n"


def render_json(report: Report) -> str:
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n"


def render_markdown(report: Report) -> str:
    counts = report.counts()
    lines = [
        f"# h5-shipcheck — {report.target}",
        "",
        f"**Score: {report.score}/100** · {report.files} files · "
        f"{report.total_bytes / 1_000_000:.2f} MB · "
        f"{counts['error']} errors / {counts['warn']} warnings / {counts['info']} info",
        "",
    ]
    if not report.findings:
        lines.append("No findings. Ship it. 🚀")
    else:
        lines += ["| Severity | Rule | Finding | Where |", "|---|---|---|---|"]
        for f in report.findings:
            where = f"{f.file}:{f.line}" if f.file and f.line else f.file
            msg = f.message.replace("|", "\\|")
            lines.append(f"| {f.severity} | `{f.rule}` | {msg} | {where} |")
        lines += ["", "## How to fix", ""]
        seen: set[str] = set()
        for f in report.findings:
            if f.hint and f.rule not in seen:
                seen.add(f.rule)
                lines.append(f"- **`{f.rule}`** — {f.hint}")
    return "\n".join(lines) + "\n"


RENDERERS = {"text": render_text, "json": render_json, "md": render_markdown}
