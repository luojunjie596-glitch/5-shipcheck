"""Static checks for HTML5 game packages.

The goal is narrow and practical: catch the boring, publish-blocking
problems that only show up after a game is inside someone else's
container (an iframe portal, a webview feed, an offline player):

* missing / case-mismatched asset references
* external CDN dependencies that break offline or behind a CSP
* long-press context menus and scroll gestures fighting the host app
* keyboard-only input on a touch-first surface
* autoplay audio, missing viewport, no canvas resize handling
* package size blow-ups

Everything is standard-library only and read-only: scanning never
modifies the package and never executes game code.
"""

from __future__ import annotations

import os
import re
import zipfile
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

SEVERITIES = ("error", "warn", "info")
_DEDUCTION = {"error": 15, "warn": 5, "info": 1}

TEXT_SUFFIXES = {".html", ".htm", ".js", ".mjs", ".css", ".json", ".txt", ".md", ".svg"}
HTML_SUFFIXES = {".html", ".htm"}


@dataclass
class Finding:
    rule: str
    severity: str  # error | warn | info
    message: str
    hint: str = ""
    file: str = ""
    line: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Report:
    target: str
    files: int = 0
    total_bytes: int = 0
    findings: list[Finding] = field(default_factory=list)

    @property
    def score(self) -> int:
        return max(0, 100 - sum(_DEDUCTION[f.severity] for f in self.findings))

    def counts(self) -> dict[str, int]:
        out = {s: 0 for s in SEVERITIES}
        for f in self.findings:
            out[f.severity] += 1
        return out

    def to_dict(self) -> dict:
        return {
            "target": self.target,
            "files": self.files,
            "total_bytes": self.total_bytes,
            "score": self.score,
            "counts": self.counts(),
            "findings": [f.to_dict() for f in self.findings],
        }


@dataclass
class _Entry:
    rel: str  # posix-style relative path
    size: int
    text: str | None = None  # decoded text for small text files


# --------------------------------------------------------------------------
# Package loading (directory, .zip, or a single .html file)
# --------------------------------------------------------------------------

def _load_entries(path: Path) -> list[_Entry]:
    entries: list[_Entry] = []
    if path.is_file() and path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                rel = info.filename.replace("\\", "/").lstrip("/")
                text = None
                if PurePosixPath(rel).suffix.lower() in TEXT_SUFFIXES and info.file_size <= 2_000_000:
                    text = zf.read(info).decode("utf-8", "replace")
                entries.append(_Entry(rel, info.file_size, text))
        return entries
    if path.is_file():
        text = None
        if path.suffix.lower() in TEXT_SUFFIXES and path.stat().st_size <= 2_000_000:
            text = path.read_text("utf-8", "replace")
        return [_Entry(path.name, path.stat().st_size, text)]
    for root, dirs, names in os.walk(path):
        dirs[:] = [d for d in dirs if d not in {".git", "__pycache__", "node_modules"}]
        for name in sorted(names):
            full = Path(root) / name
            rel = full.relative_to(path).as_posix()
            text = None
            if full.suffix.lower() in TEXT_SUFFIXES and full.stat().st_size <= 2_000_000:
                text = full.read_text("utf-8", "replace")
            entries.append(_Entry(rel, full.stat().st_size, text))
    return entries


# --------------------------------------------------------------------------
# HTML reference extraction
# --------------------------------------------------------------------------

class _RefParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.refs: list[tuple[str, str, int]] = []  # (tag, url, line)
        self.has_viewport = False
        self.has_charset = False
        self.has_title = False
        self.has_canvas = False
        self.autoplay: list[int] = []
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        line = self.getpos()[0]
        if tag == "meta":
            if (a.get("name") or "").lower() == "viewport":
                self.has_viewport = True
            if a.get("charset") or "charset" in (a.get("content") or "").lower():
                self.has_charset = True
        elif tag == "title":
            self._in_title = True
        elif tag == "canvas":
            self.has_canvas = True
        if tag in ("audio", "video") and "autoplay" in a:
            self.autoplay.append(line)
        for attr in ("src", "href"):
            url = a.get(attr)
            if url:
                self.refs.append((tag, url.strip(), line))

    def handle_data(self, data):
        if self._in_title and data.strip():
            self.has_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _is_external(url: str) -> bool:
    return url.startswith(("http://", "https://", "//"))


def _is_skippable(url: str) -> bool:
    return url.startswith(("#", "data:", "blob:", "mailto:", "tel:", "javascript:"))


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def scan_path(path: str | Path, *, max_mb: float = 50.0) -> Report:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(str(path))
    entries = _load_entries(path)
    report = Report(target=str(path), files=len(entries),
                    total_bytes=sum(e.size for e in entries))
    add = report.findings.append

    by_rel = {e.rel: e for e in entries}
    lower_map: dict[str, str] = {}
    for e in entries:
        lower_map.setdefault(e.rel.lower(), e.rel)

    html_entries = [e for e in entries if PurePosixPath(e.rel).suffix.lower() in HTML_SUFFIXES]
    all_text = "\n".join(e.text for e in entries if e.text)
    js_css_text = "\n".join(
        e.text for e in entries
        if e.text and PurePosixPath(e.rel).suffix.lower() in {".js", ".mjs", ".css", ".html", ".htm"}
    )

    # --- package shape -----------------------------------------------------
    if not html_entries:
        add(Finding("NO_HTML", "error", "No .html entry point found in the package.",
                    "Portals expect an index.html they can open."))
    elif path.is_dir() or path.suffix.lower() == ".zip":
        if "index.html" not in by_rel:
            nested = [e.rel for e in html_entries]
            add(Finding("NO_ROOT_INDEX", "warn",
                        f"No index.html at package root (found: {', '.join(nested[:3])}).",
                        "Most portals open /index.html; a nested entry often 404s."))

    total_mb = report.total_bytes / 1_000_000
    if total_mb > max_mb:
        add(Finding("SIZE_TOTAL", "error",
                    f"Package is {total_mb:.1f} MB, over the {max_mb:.0f} MB budget.",
                    "Compress audio/textures or lazy-load levels."))
    elif total_mb > max_mb / 2:
        add(Finding("SIZE_TOTAL", "warn",
                    f"Package is {total_mb:.1f} MB (budget {max_mb:.0f} MB).",
                    "Fine for some portals, too big for others; check the target limit."))
    for e in entries:
        if e.size > 10_000_000:
            add(Finding("SIZE_FILE", "warn",
                        f"{e.rel} is {e.size / 1_000_000:.1f} MB on its own.",
                        "Single huge assets stall first paint; split or compress.",
                        file=e.rel))

    # --- per-HTML checks ---------------------------------------------------
    any_canvas = False
    for entry in html_entries:
        if entry.text is None:
            continue
        parser = _RefParser()
        parser.feed(entry.text)
        any_canvas = any_canvas or parser.has_canvas
        if not parser.has_viewport:
            add(Finding("VIEWPORT", "warn", "No <meta name=\"viewport\">.",
                        "Without it, mobile webviews render at desktop width and shrink the game.",
                        file=entry.rel))
        if not parser.has_charset:
            add(Finding("CHARSET", "info", "No charset declaration.",
                        "Add <meta charset=\"utf-8\"> so text never mojibakes.",
                        file=entry.rel))
        if not parser.has_title:
            add(Finding("TITLE", "info", "Missing or empty <title>.",
                        "Portals and share sheets fall back to the file name.",
                        file=entry.rel))
        for line in parser.autoplay:
            add(Finding("AUTOPLAY", "warn", "Media element uses autoplay.",
                        "Browsers block audible autoplay; start audio on first tap instead.",
                        file=entry.rel, line=line))

        base = PurePosixPath(entry.rel).parent
        for tag, url, line in parser.refs:
            if _is_skippable(url):
                continue
            if url.startswith("http://"):
                add(Finding("MIXED_HTTP", "error", f"Plain-http reference: {url}",
                            "HTTPS portals block mixed content; use https or bundle the file.",
                            file=entry.rel, line=line))
                continue
            if _is_external(url):
                if tag in ("script", "link"):
                    add(Finding("EXT_DEP", "warn", f"External {tag} dependency: {url}",
                                "CDN deps break offline, behind CSP, and when the CDN is down. Bundle it.",
                                file=entry.rel, line=line))
                continue
            if url.startswith("/"):
                add(Finding("ABS_PATH", "warn", f"Absolute path reference: {url}",
                            "Portals serve games from a sub-path; absolute paths escape it. Use relative paths.",
                            file=entry.rel, line=line))
                continue
            ref = unquote(urlsplit(url).path)
            if not ref:
                continue
            resolved = os.path.normpath(str(base / ref)).replace(os.sep, "/")
            if resolved not in by_rel:
                actual = lower_map.get(resolved.lower())
                if actual:
                    add(Finding("CASE_MISMATCH", "error",
                                f"Reference '{ref}' only matches '{actual}' case-insensitively.",
                                "Works on macOS/Windows, 404s on Linux hosting. Match the case exactly.",
                                file=entry.rel, line=line))
                else:
                    add(Finding("MISSING_REF", "error",
                                f"Referenced file not in package: {ref}",
                                "The game will request it and get a 404 at runtime.",
                                file=entry.rel, line=line))

    # --- gesture / host-container conflicts --------------------------------
    if any_canvas or "<canvas" in all_text.lower():
        if "touch-action" not in js_css_text:
            add(Finding("TOUCH_ACTION", "warn",
                        "Canvas game without CSS touch-action.",
                        "Add `touch-action: none` on the canvas so swipes reach the game, not the host feed.",
                        ))
        if "contextmenu" not in js_css_text:
            add(Finding("LONG_PRESS_MENU", "warn",
                        "No contextmenu handler found.",
                        "Long-press opens the host app's menu mid-game. preventDefault() on contextmenu.",
                        ))
        if "resize" not in js_css_text:
            add(Finding("CANVAS_RESIZE", "warn",
                        "No resize handling found.",
                        "Rotation / container resize will stretch or crop the canvas.",
                        ))
        if "devicePixelRatio" not in js_css_text:
            add(Finding("DPR", "info",
                        "devicePixelRatio is never read.",
                        "On retina phones the canvas will look blurry; scale by DPR (cap it for perf).",
                        ))

    has_keyboard = bool(re.search(r"addEventListener\(\s*['\"]key(down|up|press)", js_css_text))
    has_pointer = bool(re.search(
        r"addEventListener\(\s*['\"](pointerdown|touchstart|mousedown|click)", js_css_text))
    if has_keyboard and not has_pointer:
        add(Finding("KEYBOARD_ONLY", "error",
                    "Keyboard input is handled but no pointer/touch input is.",
                    "Touch-first containers have no keyboard; add tap/swipe controls.",
                    ))

    if re.search(r"\blocalStorage\b", js_css_text) and "try" not in js_css_text:
        add(Finding("STORAGE_UNGUARDED", "info",
                    "localStorage used without any try/catch in the bundle.",
                    "Some webviews throw on storage access; wrap saves so the game still boots.",
                    ))

    for pattern, rule, sev, msg, hint in [
        (r"\beval\s*\(", "EVAL", "warn", "eval() is used.",
         "Strict CSPs in portals block eval; it also hides code from review."),
        (r"document\.write\s*\(", "DOC_WRITE", "warn", "document.write() is used.",
         "Blocked or parser-blocking in modern containers; build DOM nodes instead."),
        (r"window\.top\s*\.", "TOP_NAV", "warn", "Code touches window.top.",
         "Cross-origin iframes throw on window.top access; guard it."),
        (r"AudioContext\s*\(", "AUDIO_CTX", "info", "AudioContext is created in code.",
         "Create/resume it inside a user-gesture handler or it starts suspended and silent."),
    ]:
        m = re.search(pattern, js_css_text)
        if m:
            add(Finding(rule, sev, msg, hint))

    # Deterministic order: severity, then rule, then file/line.
    order = {s: i for i, s in enumerate(SEVERITIES)}
    report.findings.sort(key=lambda f: (order[f.severity], f.rule, f.file, f.line))
    return report
