"""Tests for the shaded term columns."""

import unittest

from flowchart.bands import BAND_PAD, term_bands, term_columns
from flowchart.models import Chart, Course, Term


def node(name: str, x: float, y: float, width: float) -> dict:
    return {"name": name, "pos": f"{x},{y}", "width": str(width / 72), "height": "0.5"}


class TestBands(unittest.TestCase):
    def setUp(self) -> None:
        terms = tuple(
            Term(name, (Course(name, "X", 3, (), (), (), (), i, name),))
            for i, name in enumerate("ABC")
        )
        self.chart = Chart((), terms)
        self.dot_json = {
            "bb": "0,0,300,200",
            "objects": [
                node("A (top)", 50, 180, 40),
                node("A", 50, 60, 80),
                node("B (top)", 150, 180, 60),
                node("B", 150, 100, 40),
                node("C (top)", 250, 180, 40),
                node("C", 250, 100, 80),
            ],
        }

    def test_columns_meet_midway_between_boxes(self) -> None:
        columns = term_columns(self.chart, self.dot_json)
        self.assertEqual(columns, [(0, 105), (105, 195), (195, 300)])

    def test_every_other_term_is_shaded_down_to_the_lowest_box(self) -> None:
        bands = term_bands(self.chart, self.dot_json)
        bottom = f"{60 - 18 - BAND_PAD:.2f}"
        self.assertEqual(bands.count(" P 4 "), 1)
        self.assertTrue(
            bands.endswith(
                f"P 4 105.00 {bottom} 195.00 {bottom} 195.00 200.00 105.00 200.00"
            )
        )


if __name__ == "__main__":
    unittest.main()
