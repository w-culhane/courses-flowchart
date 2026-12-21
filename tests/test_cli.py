"""End-to-end tests for the flowchart CLI."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from flowchart.cli import main

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class TestCli(unittest.TestCase):
    def test_render_dot_from_toml(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            main([str(DATA_DIR / "courses_grad.toml")])
        output = buf.getvalue()
        self.assertTrue(output.startswith('digraph "grad" {\n'))
        self.assertIn('"ECE 563" -> "ECE 721";', output)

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


if __name__ == "__main__":
    unittest.main()
