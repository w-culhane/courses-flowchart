"""Tests for layout helpers and Graphviz DOT rendering."""

import unittest

from flowchart.dot import dot_quote, format_course_label, render_dot
from flowchart.layout import (
    BUS_NODE_PREFIX,
    bundle_edges,
    isolated_group_edges,
    repeats_term_labels,
    wrap_title,
)
from flowchart.models import Chart, Course, Edge, Group, Instructor, Term


class TestLayoutAndDot(unittest.TestCase):
    def test_dot_quote_escapes_backslashes_and_quotes(self) -> None:
        self.assertEqual(dot_quote('a"b\\c'), '"a\\"b\\\\c"')

    def test_wrap_title_balances_long_titles(self) -> None:
        self.assertEqual(wrap_title("Short Title", 20), ["Short Title"])
        lines = wrap_title("Microarchitecture Security and Reverse Engineering", 21)
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(len(line) <= 21 for line in lines))

    def test_wrap_title_keeps_parentheses_whole(self) -> None:
        self.assertEqual(
            wrap_title("Physics 1 (with Calculus)", 21), ["Physics 1", "(with Calculus)"]
        )
        lines = wrap_title("Topics (a very long aside that cannot fit)", 20)
        self.assertTrue(all(len(line) <= 20 for line in lines))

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

    def test_repeats_term_labels_thresholds(self) -> None:
        small = [Term(f"T{i}", ()) for i in range(5)]
        self.assertFalse(repeats_term_labels(small))

        wide = [Term(f"T{i}", ()) for i in range(6)]
        self.assertTrue(repeats_term_labels(wide))

        tall = [
            Term(
                "T0",
                tuple(
                    Course(f"CS {i}", f"C{i}", 3, (), (), (), (), 0, f"CS {i}")
                    for i in range(5)
                ),
            )
        ]
        self.assertTrue(repeats_term_labels(tall))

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
        self.assertIn('"CS 101" -> "MATH 101" [color="#0072b2", style=dashed];', dot)
        self.assertIn('"CS 101" -> "CS 201" [color="#0072b2"];', dot)
        self.assertNotIn("Fall (bottom)", dot)

        no_legend = render_dot("sample", chart, edges, include_legend=False)
        self.assertNotIn("labelloc=b;", no_legend)
        self.assertIn("mclimit=100;", dot)
        self.assertIn("splines=spline;", dot)
        self.assertNotIn('group="CS"', dot)
        self.assertIn('group="term labels (top)"', dot)
        self.assertIn("edge [style=invis, weight=100];", dot)

    def test_legend_lists_only_line_types_in_use(self) -> None:
        courses = tuple(
            Course(code, "X", 3, (), (), (), (), 0, code) for code in ("A 1", "B 1")
        )
        chart = Chart(
            (Group("A", ("A",), (), "#b3d5e8"), Group("B", ("B",), (), "white")),
            (Term("Fall", courses),),
        )
        for edges, shown in (
            ([], set()),
            ([Edge("A 1", "B 1")], {"prerequisite"}),
            ([Edge("A 1", "B 1", is_coreq=True)], {"corequisite"}),
        ):
            with self.subTest(shown):
                dot = render_dot("sample", chart, edges)
                found = {
                    kind
                    for kind in ("prerequisite", "corequisite")
                    if f"{kind}</FONT>" in dot
                }
                self.assertEqual(found, shown)
                self.assertNotIn("<TR></TR>", dot)

    def test_bundle_edges_creates_minimal_junctions_and_separates_types(self) -> None:
        c0 = Course("M 101", "Calc", 4, (), (), (), (), 0, "M 101")
        c1 = Course("CS 201", "A", 3, (), ("M 101",), (), (), 4, "CS 201")
        c2 = Course("CS 202", "B", 3, (), ("M 101",), (), (), 4, "CS 202")
        c3 = Course("CS 301", "C", 3, (), ("M 101",), (), (), 6, "CS 301")
        c4 = Course("CS 203", "D", 3, (), (), ("M 101",), (), 4, "CS 203")
        chart = Chart(
            groups=(
                Group("Math", ("M",), (), "#fbf7c6"),
                Group("CS", ("CS",), (), "#b3e2d5"),
            ),
            terms=(
                Term("T0", (c0,)),
                Term("T1", ()),
                Term("T2", ()),
                Term("T3", ()),
                Term("T4", (c1, c2, c4)),
                Term("T5", ()),
                Term("T6", (c3,)),
            ),
        )
        edges = [
            Edge("M 101", "CS 201", is_coreq=False),
            Edge("M 101", "CS 202", is_coreq=False),
            Edge("M 101", "CS 301", is_coreq=False),
            Edge("M 101", "CS 203", is_coreq=True),
        ]

        bus_nodes, routed = bundle_edges(chart, edges)
        # Multi-target fan-out into T4 gets a 2-rank runway (junction at rank 2);
        # no redundant inline bead at rank 5 for the single final target CS 301.
        self.assertEqual(len(bus_nodes), 1)
        self.assertEqual(bus_nodes[0].term_index, 2)
        self.assertTrue(bus_nodes[0].node_id.startswith(BUS_NODE_PREFIX))

        # Coreq stays unbundled with higher weight (span >= 2).
        coreqs = [edge for edge in routed if edge.is_coreq]
        self.assertEqual(len(coreqs), 1)
        self.assertEqual((coreqs[0].source_id, coreqs[0].target_id), ("M 101", "CS 203"))

        dot = render_dot("bundled", chart, edges)
        self.assertIn("shape=point", dot)
        # Junctions and their branches keep the color of the source course.
        junction = bus_nodes[0].node_id
        self.assertIn(f'"{junction}" -> "CS 201" [color="#7f7a35"', dot)
        self.assertIn('fillcolor="#7f7a35"', dot)
        self.assertIn("arrowhead=none", dot)

    def test_render_dot_chains_courses_in_data_order(self) -> None:
        courses = tuple(
            Course(code, "X", 3, (), (), (), (), 0, code)
            for code in ("CS 300", "CS 100", "CS 200")
        )
        chart = Chart(
            groups=(Group("CS", ("CS",), (), "#b3e2cd"),),
            terms=(Term("Fall", courses),),
        )
        dot = render_dot("sample", chart, [])
        self.assertIn('"Fall (top)" -> "CS 300" -> "CS 100" -> "CS 200";', dot)

    def test_bundle_edges_skips_short_stub_junctions(self) -> None:
        src = Course("ECHM 201", "Intro", 4, (), (), (), (), 0, "ECHM 201")
        t1 = Course("ECHM 307", "Thermo", 3, (), ("ECHM 201",), (), (), 2, "ECHM 307")
        t2 = Course("ECHM 321", "Fluids", 3, (), ("ECHM 201",), (), (), 2, "ECHM 321")
        t3 = Course("EBIO 438", "Bio", 3, (), ("ECHM 201",), (), (), 3, "EBIO 438")
        t4 = Course("ECHM 328", "Reactor", 3, (), ("ECHM 201",), (), (), 5, "ECHM 328")
        chart = Chart(
            groups=(Group("ChemE", ("ECHM", "EBIO"), (), "#fae2b3"),),
            terms=(
                Term("T0", (src,)),
                Term("T1", ()),
                Term("T2", (t1, t2)),
                Term("T3", (t3,)),
                Term("T4", ()),
                Term("T5", (t4,)),
            ),
        )
        edges = [
            Edge("ECHM 201", "ECHM 307"),
            Edge("ECHM 201", "ECHM 321"),
            Edge("ECHM 201", "EBIO 438"),
            Edge("ECHM 201", "ECHM 328"),
        ]
        bus_nodes, routed = bundle_edges(chart, edges)
        # T2 targets fan out directly from ECHM 201 (no cramped stub at T1),
        # while the longer-range T3/T5 targets share a trunk junction at T2.
        self.assertEqual([b.term_index for b in bus_nodes], [2])
        direct_targets = {e.target_id for e in routed if e.source_id == "ECHM 201" and not e.is_trunk}
        self.assertEqual(direct_targets, {"ECHM 307", "ECHM 321"})

    def test_bundle_edges_groups_focused_subjects_and_broad_coreqs(self) -> None:
        src = Course("M 101", "Calc", 4, (), (), (), (), 0, "M 101")
        e1 = Course("ECHM 201", "A", 3, (), ("M 101",), (), (), 4, "ECHM 201")
        e2 = Course("EBIO 301", "B", 3, (), ("M 101",), (), (), 4, "EBIO 301")
        k1 = Course("EGEN 102", "C", 3, (), (), ("M 101",), (), 3, "EGEN 102")
        k2 = Course("EMAT 251", "D", 3, (), (), ("M 101",), (), 4, "EMAT 251")
        chart = Chart(
            groups=(
                Group("Core", ("M", "EGEN", "EMAT"), (), "#fbf7c6"),
                Group("ChemE", ("ECHM", "EBIO"), (), "#fae2b3"),
            ),
            terms=(
                Term("T0", (src,)),
                Term("T1", ()),
                Term("T2", ()),
                Term("T3", (k1,)),
                Term("T4", (e1, e2, k2)),
            ),
        )
        edges = [
            Edge("M 101", "ECHM 201", is_coreq=False),
            Edge("M 101", "EBIO 301", is_coreq=False),
            Edge("M 101", "EGEN 102", is_coreq=True),
            Edge("M 101", "EMAT 251", is_coreq=True),
        ]
        bus_nodes, _ = bundle_edges(chart, edges)
        # One prereq junction for ChemE (ECHM + EBIO) and one coreq junction for Core (EGEN + EMAT).
        self.assertEqual(len(bus_nodes), 2)

    def test_isolated_group_edges_anchor_standalone_courses(self) -> None:
        c1 = Course("CS 101", "Intro", 3, (), (), (), (), 0, "CS 101")
        c2 = Course("CS 201", "Data", 3, (), ("CS 101",), (), (), 1, "CS 201")
        c3 = Course("CS 490", "Research", 1, (), (), (), (), 2, "CS 490")
        e1 = Course("ART 101", "Drawing", 3, (), (), (), (), 0, "ART 101")
        e2 = Course("ART 201", "Painting", 3, (), (), (), (), 1, "ART 201")
        s1 = Course("MUS 101", "Choir", 1, (), (), (), (), 0, "MUS 101")
        chart = Chart(
            groups=(
                Group("CS", ("CS",), (), "#b3d5e8"),
                Group("Art", ("ART",), (), "#fae2b3"),
                Group("Music", ("MUS",), (), "white"),
            ),
            terms=(
                Term("Fall", (c1, e1, s1)),
                Term("Spring", (c2, e2)),
                Term("Fall 2", (c3,)),
            ),
        )
        edges = [Edge("CS 101", "CS 201")]

        affinity = isolated_group_edges(chart, edges)
        self.assertEqual(affinity, [("CS 201", "CS 490"), ("ART 101", "ART 201")])

        dot = render_dot("sample", chart, edges)
        self.assertIn("Invisible group affinity", dot)
        self.assertIn('"CS 201" -> "CS 490";', dot)
        self.assertIn('"ART 101" -> "ART 201";', dot)

        ungrouped = Chart(groups=(), terms=chart.terms)
        self.assertEqual(isolated_group_edges(ungrouped, edges), [])


if __name__ == "__main__":
    unittest.main()
