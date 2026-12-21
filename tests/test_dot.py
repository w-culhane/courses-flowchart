"""Tests for layout helpers and Graphviz DOT rendering."""

import unittest

from flowchart.dot import dot_quote, format_course_label, render_dot
from flowchart.layout import use_dual_timeline, wrap_title
from flowchart.models import Chart, Course, Edge, Group, Instructor, Term


class TestLayoutAndDot(unittest.TestCase):
    def test_dot_quote_escapes_backslashes_and_quotes(self) -> None:
        self.assertEqual(dot_quote('a"b\\c'), '"a\\"b\\\\c"')

    def test_wrap_title_balances_long_titles(self) -> None:
        self.assertEqual(wrap_title("Short Title", 20), ["Short Title"])
        lines = wrap_title("Microarchitecture Security and Reverse Engineering", 21)
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(len(line) <= 21 for line in lines))

    def test_format_course_label_escapes_html_and_supports_compact(self) -> None:
        course = Course(
            code="CS 101",
            title="Algorithms & <Structures>",
            credits=3,
            instructors=(Instructor("Ada", "Lovelace"),),
            prereqs=(),
            coreqs=(),
            exceptions=(),
            term_index=0,
            node_id="CS 101",
        )
        standard = format_course_label(course, "#b3d5e8")
        self.assertIn("Algorithms &amp; &lt;Structures&gt;", standard)
        self.assertIn('POINT-SIZE="13"', standard)
        self.assertIn('BGCOLOR="#b3d5e8"', standard)

        compact = format_course_label(course, "#b3d5e8", compact=True)
        self.assertIn('POINT-SIZE="11"', compact)
        self.assertIn('POINT-SIZE="10"', compact)

    def test_use_dual_timeline_thresholds(self) -> None:
        small = [Term(f"T{i}", ()) for i in range(5)]
        self.assertFalse(use_dual_timeline(small))

        wide = [Term(f"T{i}", ()) for i in range(6)]
        self.assertTrue(use_dual_timeline(wide))

        tall = [
            Term(
                "T0",
                tuple(
                    Course(f"CS {i}", f"C{i}", 3, (), (), (), (), 0, f"CS {i}")
                    for i in range(5)
                ),
            )
        ]
        self.assertTrue(use_dual_timeline(tall))

    def test_render_dot_legend_and_edges(self) -> None:
        c1 = Course("CS 101", "Intro", 3, (), (), (), (), 0, "CS 101")
        c2 = Course("MATH 101", "Calc", 4, (), (), ("CS 101",), (), 0, "MATH 101")
        c3 = Course("CS 201", "Data", 3, (), ("CS 101",), (), (), 1, "CS 201")
        chart = Chart(
            groups=(
                Group("CS", ("CS",), (), "#b3d5e8"),
                Group("Math", ("MATH",), (), "#fae2b3"),
            ),
            terms=(Term("Fall", (c1, c2)), Term("Spring", (c3,))),
        )
        edges = [
            Edge("CS 101", "MATH 101", is_coreq=True),
            Edge("CS 101", "CS 201", is_coreq=False),
        ]

        dot = render_dot("sample", chart, edges)
        self.assertTrue(dot.startswith('digraph "sample" {\n'))
        self.assertIn("labelloc=b;", dot)
        self.assertIn("CS</FONT>", dot)
        self.assertIn("Math</FONT>", dot)
        self.assertIn('"CS 101" -> "MATH 101" [style=dashed];', dot)
        self.assertIn('"CS 101" -> "CS 201";', dot)
        self.assertNotIn("Fall (bottom)", dot)

        no_legend = render_dot("sample", chart, edges, include_legend=False)
        self.assertNotIn("labelloc=b;", no_legend)
        self.assertIn("mclimit=100;", dot)
        self.assertNotIn('group="CS"', dot)
        self.assertIn('group="timeline (top)"', dot)


if __name__ == "__main__":
    unittest.main()
