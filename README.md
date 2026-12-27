# h5-shipcheck 🚀

**Pre-publish checks for HTML5 mini-games.** Catch the boring,
publish-blocking problems that only show up *after* your game is inside
someone else's container — an iframe portal, a webview feed, an offline
player — before your players do.

Zero dependencies. Python 3.10+ standard library only. Read-only: it
never modifies your package and never executes game code.

```bash
pip install h5-shipcheck        # or run from a clone, see below
h5-shipcheck ./my-game          # directory, .zip package, or single .html
```

## Why

A game that works when you double-click `index.html` can still break
the moment a portal hosts it:

- The long-press that charges your attack opens the **host app's menu**.
- A swipe that should steer the character **scrolls the feed away**.
- `Hero.PNG` loads on your Mac and **404s on Linux hosting**.
- The engine comes from a CDN that is **blocked, offline, or CSP'd**.
- Audio autoplays into a **suspended AudioContext** and stays silent.
- Keyboard controls, on a **touch-only** surface.

None of these need a browser to detect. `h5-shipcheck` statically
scans the package and reports them with file, line, and a fix hint.

## Demo

```console
$ h5-shipcheck examples/bad-game
h5-shipcheck  examples/bad-game
files: 2   size: 0.00 MB   score: 0/100   errors: 5  warnings: 8  info: 4

✗ [ERROR] CASE_MISMATCH: Reference 'Hero.PNG' only matches 'hero.png' case-insensitively.  (index.html:10)
    → Works on macOS/Windows, 404s on Linux hosting. Match the case exactly.
✗ [ERROR] KEYBOARD_ONLY: Keyboard input is handled but no pointer/touch input is.
    → Touch-first containers have no keyboard; add tap/swipe controls.
✗ [ERROR] MISSING_REF: Referenced file not in package: music.mp3  (index.html:9)
    → The game will request it and get a 404 at runtime.
! [WARN] LONG_PRESS_MENU: No contextmenu handler found.
    → Long-press opens the host app's menu mid-game. preventDefault() on contextmenu.
! [WARN] TOUCH_ACTION: Canvas game without CSS touch-action.
    → Add `touch-action: none` on the canvas so swipes reach the game, not the host feed.
...
```

And a clean game scores 100:

```console
$ h5-shipcheck examples/good-game
h5-shipcheck  examples/good-game
files: 1   size: 0.00 MB   score: 100/100   errors: 0  warnings: 0  info: 0

No findings. Ship it. 🚀
```

## Checks

| Rule | Severity | What it catches |
|---|---|---|
| `NO_HTML` / `NO_ROOT_INDEX` | error / warn | No entry point, or `index.html` not at package root |
| `MISSING_REF` | error | Referenced asset not in the package |
| `CASE_MISMATCH` | error | Reference matches only case-insensitively (Linux 404) |
| `MIXED_HTTP` | error | Plain-http reference on an HTTPS portal |
| `KEYBOARD_ONLY` | error | Keyboard input with no pointer/touch input |
| `SIZE_TOTAL` / `SIZE_FILE` | error / warn | Package or single asset over budget (`--max-mb`) |
| `EXT_DEP` | warn | External script/style dependency (CDN) |
| `ABS_PATH` | warn | Absolute `/path` reference escaping the portal sub-path |
| `AUTOPLAY` | warn | `<audio autoplay>` / `<video autoplay>` |
| `TOUCH_ACTION` | warn | Canvas without CSS `touch-action` |
| `LONG_PRESS_MENU` | warn | No `contextmenu` handler (host menu on long-press) |
| `CANVAS_RESIZE` | warn | No resize handling |
| `EVAL` / `DOC_WRITE` / `TOP_NAV` | warn | `eval()`, `document.write()`, `window.top` access |
| `VIEWPORT` | warn | Missing viewport meta |
| `CHARSET` / `TITLE` / `DPR` / `STORAGE_UNGUARDED` / `AUDIO_CTX` | info | Polish: encoding, title, retina scaling, guarded storage, audio unlock |

Score starts at 100; errors cost 15, warnings 5, info 1.

## Usage

```bash
h5-shipcheck ./my-game                  # directory
h5-shipcheck ./my-game.zip              # zipped package (itch.io style)
h5-shipcheck ./index.html               # single-file game
h5-shipcheck ./my-game --max-mb 20      # tighter size budget
h5-shipcheck ./my-game --format json    # machine-readable
h5-shipcheck ./my-game --format md -o report.md
h5-shipcheck ./my-game --fail-on warn   # stricter CI gate
```

Exit code is `1` when findings at or above `--fail-on` exist
(default: `error`), `2` for a bad path, `0` otherwise — drop it in CI
right before you zip the build:

```yaml
- name: Shipcheck the game
  run: |
    pip install h5-shipcheck
    h5-shipcheck ./dist --max-mb 50
```

### From a clone (no install)

```bash
git clone https://github.com/luojunjie596-glitch/h5-shipcheck
cd h5-shipcheck
PYTHONPATH=src python3 -m h5_shipcheck examples/good-game
python3 -m unittest discover -s tests -v
```

### As a library

```python
from h5_shipcheck import scan_path

report = scan_path("./my-game", max_mb=20)
print(report.score, report.counts())
for f in report.findings:
    print(f.severity, f.rule, f.message, f.file, f.line)
```

## Roadmap

- [ ] Per-portal profiles (`--profile itch|crazygames|playgama|webview`) with their size/gesture rules
- [ ] Parse CSS `url(...)` and JS string asset references
- [ ] Config file (`.shipcheck.toml`) to disable rules per project
- [ ] Optional headless smoke test (console errors, first-frame screenshot)

Ideas and false-positive reports welcome — open an issue with the
package shape that tripped it.

## 中文说明

`h5-shipcheck` 是给 HTML5 小游戏用的发布前质检工具：游戏在本地双击
能玩，不代表塞进别人的容器（小游戏平台、信息流 WebView、离线播放器）
还能玩。长按弹出宿主菜单、滑动被信息流抢走、文件名大小写在 Linux
上 404、CDN 依赖被 CSP 拦、自动播放音频被静音、只有键盘操作却上了
触屏——这些不用开浏览器就能静态查出来。

```bash
h5-shipcheck ./我的游戏目录     # 或 .zip 包 / 单个 index.html
h5-shipcheck ./dist --max-mb 20 --format md -o report.md
```

零依赖、只读扫描、不执行游戏代码。报错带文件和行号，并给出修复提示。

## License

MIT
