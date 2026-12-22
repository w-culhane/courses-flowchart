"""End-to-end tests for the flowchart CLI."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from flowchart.cli import main

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


class TestCli(unittest.TestCase):
    def test_render_dot_from_toml(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            main([str(DATA_DIR / "courses_grad.toml")])
        output = buf.getvalue()
        self.assertTrue(output.startswith('digraph "grad" {\n'))
        self.assertIn('"ECE 563" -> "ECE 721" [color="#0072b2"];', output)

    def test_style_svg_reads_stdin(self) -> None:
        out = io.StringIO()
        with (
            patch("sys.stdin", io.StringIO('<svg width="1"><g/></svg>')),
            redirect_stdout(out),
        ):
            main(["--style-svg"])
        self.assertIn('class="flowchart-chart"', out.getvalue())

    def test_to_json_reads_stdin(self) -> None:
        toml_text = """
[[group]]
name = "CS"
subjects = ["CS"]

[[term]]
name = "Fall"

[[term.course]]
code = "CS 101"
title = "Intro"
credits = 3
"""
        dot_json = {
            "bb": "0,0,100,100",
            "objects": [
                {
                    "_gvid": 0,
                    "name": "Fall (top)",
                    "pos": "50,80",
                    "width": "1",
                    "height": "0.5",
                },
                {
                    "_gvid": 1,
                    "name": "CS 101",
                    "pos": "50,30",
                    "width": "1",
                    "height": "0.5",
                },
            ],
            "edges": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            toml_path = Path(tmp) / "courses_mini.toml"
            toml_path.write_text(toml_text, encoding="utf-8")
            out = io.StringIO()
            with (
                patch("sys.stdin", io.StringIO(json.dumps(dot_json))),
                redirect_stdout(out),
            ):
                main(["--compact", "--to-json", str(toml_path)])
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["name"], "mini")
        self.assertEqual(len(payload["courses"]), 1)

    def test_invalid_toml_exits_with_message(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_path = Path(tmp) / "broken.toml"
            bad_path.write_text("[[term]]\ncredits = 'nope'\n", encoding="utf-8")
            with self.assertRaises(SystemExit) as ctx:
                main([str(bad_path)])
            self.assertIn(str(bad_path), str(ctx.exception))

    def test_missing_file_exits_with_message(self) -> None:
        with self.assertRaisesRegex(SystemExit, "nope.toml: No such file"):
            main(["nope.toml"])

    def test_style_svg_rejects_empty_input(self) -> None:
        with (
            patch("sys.stdin", io.StringIO("")),
            self.assertRaisesRegex(SystemExit, "no <svg>"),
        ):
            main(["--style-svg"])


@unittest.skipUnless(shutil.which("dot"), "needs Graphviz")
class TestWithGraphviz(unittest.TestCase):
    """Feed real dot output through the code that reads it."""

    COURSES = str(DATA_DIR / "courses_grad.toml")

    def run_main(self, args: list[str], stdin: str = "") -> str:
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out):
            main(args)
        return out.getvalue()

    def dot(self, layout: Path, output: str, *options: str) -> str:
        source = self.run_main(["--layout", str(layout), self.COURSES])
        return subprocess.run(
            ["dot", f"-T{output}", *options],
            input=source,
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    def test_json_holds_every_course_and_requisite(self) -> None:
        layout = ROOT / "layout" / "courses_grad.toml"
        args = ["--layout", str(layout), "--to-json", self.COURSES]
        payload = json.loads(self.run_main(args, self.dot(layout, "json")))
        wanted = {
            (code, course["id"])
            for course in payload["courses"]
            for code in course["prereqs"] + course["coreqs"]
        }
        self.assertEqual(len(payload["courses"]), 12)
        self.assertEqual({(e["from"], e["to"]) for e in payload["edges"]}, wanted)

    def test_bands_are_drawn_behind_the_chart(self) -> None:
        layout = ROOT / "layout" / "courses_grad.toml"
        args = ["--layout", str(layout), "--bands", self.COURSES]
        bands = self.run_main(args, self.dot(layout, "json")).strip()
        svg = self.dot(layout, "svg:cairo", f"-G_background={bands}")
        fill = 'fill="rgb(96.078431%, 96.078431%, 96.078431%)"'
        self.assertEqual(svg.count(fill), 1)
        self.assertLess(svg.index(fill), svg.index('fill="rgb(70.196078%'))

    def test_check_fails_when_a_limit_is_broken(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            layout = Path(tmp) / "layout.toml"
            layout.write_text("[limits]\nclearance = 9999\n", encoding="utf-8")
            args = ["--layout", str(layout), "--check", self.COURSES]
            with self.assertRaisesRegex(SystemExit, "is under 9999"):
                self.run_main(args, self.dot(layout, "json"))

    def test_custom_color_gets_its_dark_fill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            layout = Path(tmp) / "layout.toml"
            layout.write_text(
                '[colors]\nOther = "#ffffe0"\n[dark_colors]\nOther = "#3a3a10"\n',
                encoding="utf-8",
            )
            args = ["--style-svg", "--layout", str(layout), self.COURSES]
            styled = self.run_main(args, self.dot(layout, "svg:cairo"))
        fill = 'path[fill="rgb(100%, 100%, 87.843137%)"]'
        self.assertIn(f"{fill} {{ fill: #3a3a10; }}", styled)
        self.assertIn('fill="rgb(100%, 100%, 87.843137%)" fill-opacity', styled)


if __name__ == "__main__":
    unittest.main()
