"""Tests for layout files kept apart from course data."""

from pathlib import Path
import tempfile
import tomllib
import unittest

from flowchart.dot import render_dot
from flowchart.loader import load_chart, resolve_edges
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
    return Chart((Group("CS", ("CS",), (), "#b3e2d5"),), (Term("Fall", courses),))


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

    def test_custom_colors_need_one_dark_version(self) -> None:
        chart = apply_presentation(
            sample_chart(),
            Presentation(colors={"CS": "#FFFFE0"}, dark_colors={"CS": "#3a3a10"}),
        )
        self.assertEqual(chart.groups[0].color, "#ffffe0")
        self.assertEqual(chart.groups[0].dark_color, "#3a3a10")

        pair = Chart(
            tuple(Group(n, (n,), (), "#b3d5e8") for n in ("CS", "EE")), ()
        )
        for base, presentation, message in (
            (pair, Presentation({"CS": "#ffffe0"}), "needs a dark_colors entry"),
            (pair, Presentation(dark_colors={"CS": "#111111"}), "must match"),
            (pair, Presentation(dark_colors={"Art": "#111111"}), "unknown group Art"),
            (
                pair,
                Presentation({"CS": "#ffffff"}, dark_colors={"CS": "#111111"}),
                "is white",
            ),
        ):
            with self.subTest(message), self.assertRaisesRegex(DataError, message):
                apply_presentation(base, presentation)

    def linked_chart(self) -> Chart:
        courses = (
            Course("A 1", "X", 3, (), (), (), (), 0, "A 1"),
            Course("A 2", "X", 3, (), ("A 1",), (), (), 1, "A 2"),
        )
        return Chart((), (Term("Fall", courses[:1]), Term("Spring", courses[1:])))

    def test_weights_apply_to_requisites(self) -> None:
        chart = apply_presentation(
            self.linked_chart(), Presentation(weights={"A 1 -> A 2": 6})
        )
        dot = render_dot("sample", chart, resolve_edges(chart.terms))
        self.assertIn('"A 1" -> "A 2" [weight=6];', dot)
        for key in ("A 2 -> A 1", "A 1"):
            with self.subTest(key), self.assertRaisesRegex(DataError, "not a requisite"):
                apply_presentation(self.linked_chart(), Presentation(weights={key: 6}))

    def test_entries_apply_to_standard_charts_only(self) -> None:
        chart = apply_presentation(
            self.linked_chart(), Presentation(entries={"A 1 -> A 2": "top"})
        )
        edges = resolve_edges(chart.terms)
        self.assertIn('"A 1" -> "A 2" [headport=n];', render_dot("s", chart, edges))
        self.assertNotIn("headport", render_dot("s", chart, edges, compact=True))

    def test_malformed_files_are_rejected(self) -> None:
        for text, message in (
            ("[oops]\n", "unknown table oops"),
            ("order = 3\n", "order must be a table"),
            ('[colors]\nCS = "lightyellow"\n', "must be .white. or"),
            ('[weights]\n"A -> B" = 0\n', "must be a positive whole number"),
            ('[entries]\n"A -> B" = "up"\n', "must be top, right, bottom, or left"),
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
