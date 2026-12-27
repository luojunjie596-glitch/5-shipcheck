"""Command-line interface."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .checks import scan_path
from .report import RENDERERS


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="h5-shipcheck",
        description="Pre-publish checks for HTML5 mini-games: catch missing assets, "
                    "CDN dependencies, gesture conflicts and size blow-ups before "
                    "a portal container does it for you.",
    )
    p.add_argument("path", help="game directory, .zip package, or single .html file")
    p.add_argument("--format", choices=sorted(RENDERERS), default="text",
                   help="output format (default: text)")
    p.add_argument("--max-mb", type=float, default=50.0,
                   help="package size budget in MB (default: 50)")
    p.add_argument("--fail-on", choices=("error", "warn", "never"), default="error",
                   help="exit 1 when findings at/above this severity exist (default: error)")
    p.add_argument("-o", "--output", help="write the report to this file instead of stdout")
    p.add_argument("--version", action="version", version=f"h5-shipcheck {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = scan_path(args.path, max_mb=args.max_mb)
    except FileNotFoundError:
        print(f"h5-shipcheck: no such path: {args.path}", file=sys.stderr)
        return 2
    rendered = RENDERERS[args.format](report)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(rendered)
    else:
        sys.stdout.write(rendered)
    counts = report.counts()
    if args.fail_on == "error" and counts["error"]:
        return 1
    if args.fail_on == "warn" and (counts["error"] or counts["warn"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
