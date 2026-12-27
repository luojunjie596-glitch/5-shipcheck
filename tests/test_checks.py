import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from h5_shipcheck import scan_path
from h5_shipcheck.cli import main
from h5_shipcheck.report import render_json, render_markdown, render_text

ROOT = Path(__file__).resolve().parents[1]


def rules(report):
    return {f.rule for f in report.findings}


class ExampleGamesTest(unittest.TestCase):
    def test_good_game_is_clean(self):
        report = scan_path(ROOT / "examples" / "good-game")
        self.assertEqual(report.findings, [])
        self.assertEqual(report.score, 100)

    def test_bad_game_trips_the_classics(self):
        report = scan_path(ROOT / "examples" / "bad-game")
        expected = {
            "CASE_MISMATCH", "KEYBOARD_ONLY", "MISSING_REF", "MIXED_HTTP",
            "ABS_PATH", "AUTOPLAY", "EXT_DEP", "LONG_PRESS_MENU",
            "TOUCH_ACTION", "VIEWPORT", "EVAL",
        }
        self.assertTrue(expected.issubset(rules(report)), rules(report))
        self.assertGreater(report.counts()["error"], 0)
        self.assertLess(report.score, 50)


class PackageShapesTest(unittest.TestCase):
    def make_game(self, tmp, html, extra=None):
        game = Path(tmp) / "game"
        game.mkdir()
        (game / "index.html").write_text(html, encoding="utf-8")
        for name, content in (extra or {}).items():
            (game / name).write_text(content, encoding="utf-8")
        return game

    def test_zip_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = self.make_game(tmp, "<html><head><title>x</title></head></html>")
            zpath = Path(tmp) / "game.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.write(game / "index.html", "index.html")
            report = scan_path(zpath)
            self.assertEqual(report.files, 1)
            self.assertNotIn("NO_ROOT_INDEX", rules(report))

    def test_nested_index_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "game"
            (game / "dist").mkdir(parents=True)
            (game / "dist" / "index.html").write_text("<title>x</title>", encoding="utf-8")
            self.assertIn("NO_ROOT_INDEX", rules(scan_path(game)))

    def test_no_html_is_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "game"
            game.mkdir()
            (game / "readme.txt").write_text("hi", encoding="utf-8")
            report = scan_path(game)
            self.assertIn("NO_HTML", rules(report))

    def test_missing_path_raises(self):
        with self.assertRaises(FileNotFoundError):
            scan_path("/definitely/not/here")

    def test_size_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = self.make_game(tmp, "<title>x</title>",
                                  {"big.bin": "x" * 300_000})
            report = scan_path(game, max_mb=0.1)
            self.assertIn("SIZE_TOTAL", rules(report))

    def test_relative_ref_in_subdir_resolves(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "game"
            (game / "levels").mkdir(parents=True)
            (game / "index.html").write_text(
                '<title>x</title><script src="levels/a.js"></script>', encoding="utf-8")
            (game / "levels" / "a.js").write_text("1", encoding="utf-8")
            self.assertNotIn("MISSING_REF", rules(scan_path(game)))


class ReportAndCliTest(unittest.TestCase):
    def test_renderers(self):
        report = scan_path(ROOT / "examples" / "bad-game")
        self.assertIn("MISSING_REF", render_text(report))
        data = json.loads(render_json(report))
        self.assertEqual(data["score"], report.score)
        self.assertIn("| Severity |", render_markdown(report))

    def test_cli_exit_codes(self):
        self.assertEqual(main([str(ROOT / "examples" / "good-game")]), 0)
        self.assertEqual(main([str(ROOT / "examples" / "bad-game")]), 1)
        self.assertEqual(
            main([str(ROOT / "examples" / "bad-game"), "--fail-on", "never"]), 0)
        self.assertEqual(main(["/definitely/not/here"]), 2)


if __name__ == "__main__":
    unittest.main()
