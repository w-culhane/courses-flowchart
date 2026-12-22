"""Tests for layout measurements and the course-order search helpers."""

from contextlib import redirect_stdout
import io
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from flowchart.models import Chart, Course, Term
from flowchart.quality import Quality, measure
from flowchart.tune import Candidate, main, mutate, order_of, reorder, select


def chart_of(*ids: str) -> Chart:
    courses = tuple(Course(i, "X", 3, (), (), (), (), 0, i) for i in ids)
    return Chart((), (Term("Fall", courses),))


def geometry(positions: dict, edges: list) -> dict:
    """Build dot JSON with 10 pt boxes; edges are (tail, head, control points)."""
    ids = {name: index for index, name in enumerate(positions)}
    return {
        "bb": "0,0,200,100",
        "objects": [
            {
                "_gvid": ids[name],
                "name": name,
                "pos": f"{x},{y}",
                "width": str(10 / 72),
                "height": str(10 / 72),
            }
            for name, (x, y) in positions.items()
        ],
        "edges": [
            {
                "tail": ids[tail],
                "head": ids[head],
                "_draw_": [{"op": "b", "points": points}],
            }
            for tail, head, points in edges
        ],
    }


def straight(x0: float, y0: float, x1: float, y1: float) -> list:
    return [[x0 + (x1 - x0) * t / 3, y0 + (y1 - y0) * t / 3] for t in range(4)]


class TestQuality(unittest.TestCase):
    def test_crossing_lines_and_clearance(self) -> None:
        dot_json = geometry(
            {"A": (0, 0), "B": (0, 90), "C": (100, 90), "D": (100, 0), "E": (50, 60)},
            [("A", "C", straight(5, 0, 95, 91)), ("B", "D", straight(5, 90, 95, 0))],
        )
        quality = measure(chart_of(*"ABCDE"), dot_json)
        self.assertEqual((quality.crossings, quality.tangles), (1, 0))
        self.assertAlmostEqual(quality.detour, 0, places=6)
        self.assertGreater(quality.clearance, 0)
        self.assertLess(quality.clearance, 10)

    def test_lines_from_one_course_that_cross_are_tangled(self) -> None:
        weave = [[5, 0], [40, 80], [60, -80], [95, 1]]
        dot_json = geometry(
            {"A": (0, 0), "B": (100, 0), "C": (100, 20)},
            [("A", "B", weave), ("A", "C", straight(5, 2, 95, -2))],
        )
        quality = measure(chart_of(*"ABC"), dot_json)
        self.assertGreaterEqual(quality.tangles, 1)
        self.assertGreater(quality.detour, 0.1)

    def test_clearance_sees_boxes_between_coarse_samples(self) -> None:
        # Coarse samples on this line are 125 pt apart; the box sits between two.
        dot_json = geometry(
            {"A": (0, 0), "B": (2000, 0), "C": (1062, 6)},
            [("A", "B", straight(0, 0, 2000, 0))],
        )
        quality = measure(chart_of(*"ABC"), dot_json)
        self.assertAlmostEqual(quality.clearance, 1, places=6)

    def test_invisible_edges_are_ignored(self) -> None:
        dot_json = geometry(
            {"A": (0, 0), "B": (100, 0), "C": (0, 50)},
            [
                ("A", "B", straight(5, 0, 95, 0)),
                ("C", "B", straight(0, -9, 95, 12)),
            ],
        )
        self.assertEqual(measure(chart_of("A", "B", "C"), dot_json).crossings, 1)
        dot_json["edges"][1]["style"] = "invis"
        self.assertEqual(measure(chart_of("A", "B", "C"), dot_json).crossings, 0)

    def test_violations_respect_limit_direction(self) -> None:
        quality = Quality(10, 1, 0.5, 6.0, 0, 100)
        limits = {"crossings": 10, "tangles": 0, "clearance": 8}
        self.assertEqual(
            quality.violations(limits),
            ["tangles 1 is over 0", "clearance 6.0 is under 8"],
        )


class TestTuneHelpers(unittest.TestCase):
    def test_mutate_only_permutes_courses(self) -> None:
        chart = chart_of("A", "B", "C")
        order = order_of(chart)
        rng = random.Random(1)
        for _ in range(20):
            order = mutate(order, rng)
            self.assertEqual(sorted(order["Fall"]), ["A", "B", "C"])
            self.assertEqual(order_of(reorder(chart, order)), order)

    def test_select_drops_duplicates_and_ranks_failures_last(self) -> None:
        good = Candidate({"Fall": ("A",)}, (Quality(1, 0, 0, 9, 0, 0),))
        failed = Candidate({"Fall": ("B",)})
        self.assertEqual(select([failed, good, good]), [good, failed])

    def test_select_prefers_orders_within_limits(self) -> None:
        quality = Quality(1, 0, 0, 9, 0, 0)
        within = Candidate({"Fall": ("A",)}, (quality, quality))
        broken = Candidate({"Fall": ("B",)}, (quality,), ("tangles 1 is over 0",))
        self.assertLess(broken.score, within.score)
        self.assertEqual(select([broken, within]), [within, broken])


class TestTuneMain(unittest.TestCase):
    COURSES = """
[[group]]
name = "CS"
subjects = ["CS"]
[[term]]
name = "Fall"
[[term.course]]
code = "CS 1"
title = "A"
credits = 3
[[term.course]]
code = "CS 2"
title = "B"
credits = 3
"""
    LAYOUT = '[limits]\ntangles = 0\n\n[order]\n"Fall" = ["CS 1", "CS 2"]\n'

    def run_main(self, courses: str, edited: str | None = None) -> tuple[str, str, str]:
        """Run tune with a stubbed search; return output, exit message, and layout."""
        quality = Quality(1, 0, 0, 9, 0, 0)
        current = Candidate({"Fall": ("CS 1", "CS 2")}, (quality,), ("over",))
        best = Candidate({"Fall": ("CS 2", "CS 1")}, (quality,))
        with tempfile.TemporaryDirectory() as tmp:
            course_path, layout_path = Path(tmp) / "c.toml", Path(tmp) / "l.toml"
            course_path.write_text(courses, encoding="utf-8")
            layout_path.write_text(self.LAYOUT, encoding="utf-8")

            def search(*args: object, **kwargs: object) -> tuple:
                if edited is not None:
                    layout_path.write_text(edited, encoding="utf-8")
                return current, best

            out, message = io.StringIO(), ""
            with patch("flowchart.tune.search", search), redirect_stdout(out):
                try:
                    main([str(course_path), str(layout_path), "--variant", "X", ""])
                except SystemExit as error:
                    message = str(error)
            return out.getvalue(), message, layout_path.read_text(encoding="utf-8")

    def test_keeps_other_edits_made_during_the_search(self) -> None:
        edited = self.LAYOUT.replace("tangles = 0", "tangles = 5")
        _, message, layout = self.run_main(self.COURSES, edited)
        self.assertEqual(message, "")
        self.assertIn("tangles = 5", layout)
        self.assertLess(layout.index("CS 2"), layout.index("CS 1"))

    def test_leaves_an_order_edited_during_the_search(self) -> None:
        edited = self.LAYOUT.replace('"CS 1", "CS 2"', '"CS 2"')
        output, message, layout = self.run_main(self.COURSES, edited)
        self.assertIn("edited during the search", message)
        self.assertIn('"CS 1"', output)
        self.assertEqual(layout, edited)

    def test_names_the_course_file_when_it_is_invalid(self) -> None:
        _, message, _ = self.run_main(self.COURSES.replace("3", '"x"'))
        self.assertIn("c.toml: ", message)


if __name__ == "__main__":
    unittest.main()
