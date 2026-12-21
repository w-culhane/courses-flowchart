"""Tests for layout files kept apart from course data."""

from pathlib import Path
import tempfile
import tomllib
import unittest

from flowchart.loader import load_chart
from flowchart.models import Chart, Course, DataError, Group, Term
from flowchart.presentation import (
    Presentation,
    apply_presentation,
    load_presentation,
    replace_order,
)

ROOT = Path(__file__).resolve().parent.parent


def sample_chart() -> Chart:
    courses = tuple(
        Course(code, "X", 3, (), (), (), (), 0, code)
        for code in ("CS 100", "CS 200", "CS 300")
    )
    return Chart((Group("CS", ("CS",), (), "#b3e2cd"),), (Term("Fall", courses),))


class TestPresentation(unittest.TestCase):
    def test_reorders_and_recolors_with_unlisted_courses_last(self) -> None:
        chart = apply_presentation(
            sample_chart(),
            Presentation({"CS": "white"}, {}, {"Fall": ["CS 300", "CS 200"]}),
        )
        codes = [course.code for course in chart.terms[0].courses]
        self.assertEqual(codes, ["CS 300", "CS 200", "CS 100"])
        self.assertEqual(chart.groups[0].color, "white")

    def test_unknown_names_are_rejected(self) -> None:
        for presentation, message in (
            (Presentation(colors={"Art": "red"}), "unknown group Art"),
            (Presentation(order={"Spring": []}), "unknown term Spring"),
            (Presentation(order={"Fall": ["CS 999"]}), "Fall has no CS 999"),
            (Presentation(order={"Fall": ["CS 100"] * 2}), "lists a course twice"),
        ):
            with self.subTest(message), self.assertRaisesRegex(DataError, message):
                apply_presentation(sample_chart(), presentation)

    def test_malformed_files_are_rejected(self) -> None:
        for text, message in (
            ("[oops]\n", "unknown table oops"),
            ("order = 3\n", "order must be a table"),
            ("[limits]\nspeed = 1\n", "unknown limit speed"),
            ("[limits]\ncrossings = true\n", "must be a number"),
            ('[order]\nFall = "CS 100"\n', "must be a list of strings"),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "layout.toml"
                path.write_text(text, encoding="utf-8")
                with self.subTest(text), self.assertRaisesRegex(DataError, message):
                    load_presentation(path)

    def test_replace_order_keeps_other_settings(self) -> None:
        text = '# Note\n[limits]\ntangles = 0\n\n[order]\n"Fall" = ["CS 100"]\n'
        updated = replace_order(text, {"Fall": ("CS 200", "CS 100")})
        self.assertTrue(updated.startswith("# Note\n[limits]\ntangles = 0\n"))
        self.assertEqual(
            tomllib.loads(updated)["order"], {"Fall": ["CS 200", "CS 100"]}
        )
        with self.assertRaisesRegex(DataError, "last table"):
            replace_order("[order]\n[limits]\n", {})

    def test_repository_layouts_match_their_data(self) -> None:
        for data_path in (ROOT / "data").glob("courses_*.toml"):
            with self.subTest(data_path.name):
                presentation = load_presentation(ROOT / "layout" / data_path.name)
                apply_presentation(load_chart(data_path), presentation)


if __name__ == "__main__":
    unittest.main()
