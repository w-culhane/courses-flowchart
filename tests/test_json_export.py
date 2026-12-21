"""Tests for Graphviz -Tjson to web layout JSON conversion."""

import unittest

from flowchart.json_export import JSON_CANVAS_PAD, build_layout_json
from flowchart.models import Chart, Course, Group, Instructor, Term
from flowchart.theme import DARK_PALETTE


class TestJsonExport(unittest.TestCase):
    def test_build_layout_json_transforms_coordinates_and_edges(self) -> None:
        c1 = Course(
            "CS 101",
            "Intro",
            3,
            (Instructor("Ada", "Lovelace"),),
            (),
            (),
            (),
            0,
            "CS 101",
        )
        c2 = Course(
            "CS 102",
            "Systems",
            4,
            (),
            ("CS 101",),
            (),
            (),
            1,
            "CS 102",
        )
        chart = Chart(
            groups=(Group("CS", ("CS",), (), "#b3d5e8"),),
            terms=(Term("Fall", (c1,)), Term("Spring", (c2,))),
        )

        dot_json = {
            "bb": "0,0,200,100",
            "objects": [
                {
                    "_gvid": 0,
                    "name": "Fall (top)",
                    "pos": "50,90",
                    "width": "1.0",
                    "height": "0.5",
                },
                {
                    "_gvid": 1,
                    "name": "Spring (top)",
                    "pos": "150,90",
                    "width": "1.0",
                    "height": "0.5",
                },
                {
                    "_gvid": 2,
                    "name": "CS 101",
                    "pos": "50,40",
                    "_ldraw_": [
                        {
                            "op": "P",
                            "points": [[10, 20], [90, 20], [90, 60], [10, 60]],
                        }
                    ],
                },
                {
                    "_gvid": 3,
                    "name": "CS 102",
                    "pos": "150,40",
                    "_ldraw_": [
                        {
                            "op": "p",
                            "points": [[110, 20], [190, 20], [190, 60], [110, 60]],
                        }
                    ],
                },
            ],
            "edges": [
                # Invisible layout edge must be dropped
                {"tail": 0, "head": 2, "style": "invis", "_draw_": []},
                # Timeline edge
                {
                    "tail": 0,
                    "head": 1,
                    "_draw_": [{"op": "b", "points": [[80, 90], [120, 90]]}],
                    "_hdraw_": [
                        {"op": "P", "points": [[120, 90], [115, 93], [115, 87]]}
                    ],
                },
                # Course edge with cubic Bezier spline
                {
                    "tail": 2,
                    "head": 3,
                    "style": "dashed",
                    "_draw_": [
                        {
                            "op": "b",
                            "points": [[90, 40], [95, 40], [105, 40], [110, 40]],
                        }
                    ],
                    "_hdraw_": [
                        {"op": "P", "points": [[110, 40], [104, 43], [104, 37]]}
                    ],
                },
            ],
        }

        payload = build_layout_json("demo", chart, dot_json)

        self.assertEqual(payload["name"], "demo")
        self.assertEqual(payload["width"], 200 + 2 * JSON_CANVAS_PAD)
        self.assertEqual(payload["height"], 100 + 2 * JSON_CANVAS_PAD)
        self.assertEqual(
            payload["groups"],
            [
                {
                    "name": "CS",
                    "color": "#b3d5e8",
                    "dark_color": DARK_PALETTE["#b3d5e8"],
                    "line_color": "#0072b2",
                    "dark_line_color": "#6cb4e4",
                }
            ],
        )

        # CS 101 rect: gx in [10, 90], gy in [20, 60] -> x=10+8=18, y=(100+8)-60=48
        course1 = payload["courses"][0]
        self.assertEqual(course1["x"], 18.0)
        self.assertEqual(course1["y"], 48.0)
        self.assertEqual(course1["w"], 80.0)
        self.assertEqual(course1["h"], 40.0)
        self.assertEqual(course1["instructor_label"], "A. Lovelace")

        self.assertEqual(len(payload["timeline_edges"]), 1)
        self.assertEqual(len(payload["edges"]), 1)
        edge = payload["edges"][0]
        self.assertEqual(edge["from"], "CS 101")
        self.assertEqual(edge["to"], "CS 102")
        self.assertTrue(edge["is_coreq"])
        self.assertTrue(edge["d"].startswith("M 98.0 68.0 C "))
        self.assertIn("118.0,68.0", edge["arrow"])

    def test_build_layout_json_stitches_bundled_bus_edges(self) -> None:
        c1 = Course("CS 101", "Intro", 3, (), (), (), (), 0, "CS 101")
        c2 = Course("CS 201", "Algo", 3, (), ("CS 101",), (), (), 2, "CS 201")
        c3 = Course("CS 202", "Arch", 3, (), ("CS 101",), (), (), 2, "CS 202")
        chart = Chart(
            groups=(Group("CS", ("CS",), (), "#b3d5e8"),),
            terms=(Term("T0", (c1,)), Term("T1", ()), Term("T2", (c2, c3))),
        )
        bus_id = "__bus:CS 101|prereq|CS|CS:r1"
        dot_json = {
            "bb": "0,0,300,120",
            "objects": [
                {"_gvid": 0, "name": "T0 (top)", "pos": "50,110", "width": "1", "height": "0.3"},
                {"_gvid": 1, "name": "T1 (top)", "pos": "150,110", "width": "1", "height": "0.3"},
                {"_gvid": 2, "name": "T2 (top)", "pos": "250,110", "width": "1", "height": "0.3"},
                {"_gvid": 3, "name": "CS 101", "pos": "50,60", "width": "1", "height": "0.5"},
                {"_gvid": 4, "name": bus_id, "pos": "150,60", "width": "0.04", "height": "0.04"},
                {"_gvid": 5, "name": "CS 201", "pos": "250,80", "width": "1", "height": "0.5"},
                {"_gvid": 6, "name": "CS 202", "pos": "250,40", "width": "1", "height": "0.5"},
            ],
            "edges": [
                {
                    "tail": 3,
                    "head": 4,
                    "_draw_": [{"op": "b", "points": [[86, 60], [110, 60], [130, 60], [148, 60]]}],
                },
                {
                    "tail": 4,
                    "head": 5,
                    "_draw_": [{"op": "b", "points": [[152, 60], [180, 70], [200, 75], [214, 80]]}],
                    "_hdraw_": [{"op": "P", "points": [[214, 80], [208, 83], [208, 77]]}],
                },
                {
                    "tail": 4,
                    "head": 6,
                    "_draw_": [{"op": "b", "points": [[152, 60], [180, 50], [200, 45], [214, 40]]}],
                    "_hdraw_": [{"op": "P", "points": [[214, 40], [208, 43], [208, 37]]}],
                },
            ],
        }

        payload = build_layout_json("bundled", chart, dot_json)
        self.assertEqual(len(payload["courses"]), 3)
        self.assertEqual(len(payload["edges"]), 2)
        self.assertEqual(
            [(e["from"], e["to"]) for e in payload["edges"]],
            [("CS 101", "CS 201"), ("CS 101", "CS 202")],
        )
        for edge in payload["edges"]:
            self.assertIn(" L ", edge["d"])
            self.assertTrue(edge["arrow"])
        self.assertEqual(
            payload["junctions"],
            [{"from": "CS 101", "group": "CS", "x": 158.0, "y": 68.0}],
        )


if __name__ == "__main__":
    unittest.main()
