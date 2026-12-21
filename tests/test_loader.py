"""Tests for TOML loading, schema validation, and requisite edge resolution."""

from pathlib import Path
import tempfile
import unittest

from flowchart.loader import (
    load_chart,
    load_groups,
    load_terms,
    resolve_edges,
    validate_data,
)
from flowchart.models import Course, DataError, Edge, Instructor, Term
from flowchart.theme import PALETTE

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class TestModels(unittest.TestCase):
    def test_instructor_labels(self) -> None:
        empty = Course("CS 101", "Intro", 3, (), (), (), (), 0, "CS 101")
        self.assertEqual(empty.instructor_label, "N/A")

        one = Course(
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
        self.assertEqual(one.instructor_label, "A. Lovelace")

        two = Course(
            "CS 101",
            "Intro",
            3,
            (Instructor("Ada", "Lovelace"), Instructor("Grace", "Hopper")),
            (),
            (),
            (),
            0,
            "CS 101",
        )
        self.assertEqual(two.instructor_label, "A. Lovelace/G. Hopper")

    def test_term_total_credits(self) -> None:
        term = Term(
            "Fall 2025",
            (
                Course("CS 101", "A", 3, (), (), (), (), 0, "CS 101"),
                Course("CS 102", "B", 4, (), (), (), (), 0, "CS 102"),
            ),
        )
        self.assertEqual(term.total_credits, 7)


class TestValidationAndLoading(unittest.TestCase):
    def test_real_data_files_load_and_resolve(self) -> None:
        for name in ("courses_grad.toml", "courses_undergrad.toml"):
            with self.subTest(file=name):
                chart = load_chart(DATA_DIR / name)
                edges = resolve_edges(chart.terms)
                self.assertGreater(len(chart.terms), 0)
                self.assertGreater(len(edges), 0)

    def test_unknown_and_missing_keys_rejected(self) -> None:
        with self.assertRaisesRegex(DataError, "unknown key"):
            validate_data({"bogus": []})

        with self.assertRaisesRegex(DataError, "missing credits"):
            validate_data(
                {
                    "term": [
                        {
                            "name": "Fall 2025",
                            "course": [{"code": "CS 101", "title": "Intro"}],
                        }
                    ]
                }
            )

    def test_invalid_field_types_rejected(self) -> None:
        cases = [
            ("bool credits", True),
            ("negative credits", -1),
            ("string credits", "3"),
        ]
        for label, bad_credits in cases:
            with self.subTest(label=label):
                with self.assertRaisesRegex(DataError, "non-negative integer"):
                    validate_data(
                        {
                            "term": [
                                {
                                    "name": "Fall 2025",
                                    "course": [
                                        {
                                            "code": "CS 101",
                                            "title": "Intro",
                                            "credits": bad_credits,
                                        }
                                    ],
                                }
                            ]
                        }
                    )

        with self.assertRaisesRegex(DataError, "non-empty string"):
            validate_data({"group": [{"name": "   ", "subjects": ["CS"]}]})

    def test_group_loading_and_precedence(self) -> None:
        toml_text = """
[[group]]
name = "Special"
courses = ["CS 200"]

[[group]]
name = "CS Core"
subjects = ["CS"]

[[term]]
name = "Fall 2025"

[[term.course]]
code = "CS 101"
title = "Intro"
credits = 3

[[term.course]]
code = "CS 200"
title = "Special Topics"
credits = 3
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "courses_test.toml"
            path.write_text(toml_text, encoding="utf-8")
            chart = load_chart(path)

        c101, c200 = chart.terms[0].courses
        self.assertEqual(chart.group_of(c200).name, "Special")
        self.assertEqual(chart.color_of(c200), PALETTE[0])
        self.assertEqual(chart.group_of(c101).name, "CS Core")
        self.assertEqual(chart.color_of(c101), PALETTE[1])

    def test_group_errors(self) -> None:
        with self.assertRaisesRegex(DataError, "list subjects or courses"):
            load_groups({"group": [{"name": "Empty"}]})

        with self.assertRaisesRegex(DataError, "in both A and B"):
            load_groups(
                {
                    "group": [
                        {"name": "A", "subjects": ["CS"]},
                        {"name": "B", "subjects": ["CS"]},
                    ]
                }
            )

        too_many = [
            {"name": f"G{i}", "subjects": [f"S{i}"]}
            for i in range(len(PALETTE) + 1)
        ]
        with self.assertRaisesRegex(DataError, "at most"):
            load_groups({"group": too_many})

    def test_ungrouped_course_raises(self) -> None:
        toml_text = """
[[group]]
name = "CS"
subjects = ["CS"]

[[term]]
name = "Fall 2025"

[[term.course]]
code = "MATH 101"
title = "Calculus"
credits = 4
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "courses_test.toml"
            path.write_text(toml_text, encoding="utf-8")
            with self.assertRaisesRegex(DataError, "in no group"):
                load_chart(path)

    def test_duplicate_course_codes_receive_unique_node_ids(self) -> None:
        terms = load_terms(
            {
                "term": [
                    {
                        "name": "Fall",
                        "course": [{"code": "CS 490", "title": "Research", "credits": 1}],
                    },
                    {
                        "name": "Spring",
                        "course": [{"code": "CS 490", "title": "Research", "credits": 2}],
                    },
                ]
            }
        )
        self.assertEqual(terms[0].courses[0].node_id, "CS 490-1")
        self.assertEqual(terms[1].courses[0].node_id, "CS 490-2")


class TestResolveEdges(unittest.TestCase):
    def test_valid_prereqs_coreqs_and_exceptions(self) -> None:
        terms = load_terms(
            {
                "term": [
                    {
                        "name": "Fall",
                        "course": [
                            {"code": "A 1", "title": "A1", "credits": 3},
                            {
                                "code": "A 2",
                                "title": "A2",
                                "credits": 3,
                                "prereqs": ["A 1"],
                                "exceptions": ["A 1"],
                            },
                        ],
                    },
                    {
                        "name": "Spring",
                        "course": [
                            {
                                "code": "A 3",
                                "title": "A3",
                                "credits": 3,
                                "prereqs": ["A 2"],
                                "coreqs": ["A 1"],
                            }
                        ],
                    },
                ]
            }
        )
        edges = resolve_edges(terms)
        self.assertEqual(
            edges,
            [
                Edge("A 1", "A 2", is_coreq=False),
                Edge("A 2", "A 3", is_coreq=False),
                Edge("A 1", "A 3", is_coreq=True),
            ],
        )

    def test_prereq_not_earlier_without_exception_fails(self) -> None:
        terms = load_terms(
            {
                "term": [
                    {
                        "name": "Fall",
                        "course": [
                            {"code": "A 1", "title": "A1", "credits": 3},
                            {
                                "code": "A 2",
                                "title": "A2",
                                "credits": 3,
                                "prereqs": ["A 1"],
                            },
                        ],
                    }
                ]
            }
        )
        with self.assertRaisesRegex(DataError, "not from an earlier term"):
            resolve_edges(terms)

    def test_unneeded_exception_fails(self) -> None:
        terms = load_terms(
            {
                "term": [
                    {
                        "name": "Fall",
                        "course": [{"code": "A 1", "title": "A1", "credits": 3}],
                    },
                    {
                        "name": "Spring",
                        "course": [
                            {
                                "code": "A 2",
                                "title": "A2",
                                "credits": 3,
                                "prereqs": ["A 1"],
                                "exceptions": ["A 1"],
                            }
                        ],
                    },
                ]
            }
        )
        with self.assertRaisesRegex(DataError, "unneeded"):
            resolve_edges(terms)

    def test_exception_not_in_prereqs_fails(self) -> None:
        terms = load_terms(
            {
                "term": [
                    {
                        "name": "Fall",
                        "course": [
                            {
                                "code": "A 1",
                                "title": "A1",
                                "credits": 3,
                                "exceptions": ["A 0"],
                            }
                        ],
                    }
                ]
            }
        )
        with self.assertRaisesRegex(DataError, "not a prereq"):
            resolve_edges(terms)

    def test_coreq_from_later_term_fails(self) -> None:
        terms = load_terms(
            {
                "term": [
                    {
                        "name": "Fall",
                        "course": [
                            {
                                "code": "A 1",
                                "title": "A1",
                                "credits": 3,
                                "coreqs": ["A 2"],
                            }
                        ],
                    },
                    {
                        "name": "Spring",
                        "course": [{"code": "A 2", "title": "A2", "credits": 3}],
                    },
                ]
            }
        )
        with self.assertRaisesRegex(DataError, "from a later term"):
            resolve_edges(terms)

    def test_unknown_and_ambiguous_requisites_fail(self) -> None:
        unknown_terms = load_terms(
            {
                "term": [
                    {
                        "name": "Fall",
                        "course": [
                            {
                                "code": "A 1",
                                "title": "A1",
                                "credits": 3,
                                "prereqs": ["MISSING 101"],
                            }
                        ],
                    }
                ]
            }
        )
        with self.assertRaisesRegex(DataError, "unknown prereq"):
            resolve_edges(unknown_terms)

        ambiguous_terms = load_terms(
            {
                "term": [
                    {
                        "name": "Fall",
                        "course": [{"code": "A 1", "title": "A1", "credits": 1}],
                    },
                    {
                        "name": "Spring",
                        "course": [{"code": "A 1", "title": "A1", "credits": 1}],
                    },
                    {
                        "name": "Summer",
                        "course": [
                            {
                                "code": "A 2",
                                "title": "A2",
                                "credits": 3,
                                "prereqs": ["A 1"],
                            }
                        ],
                    },
                ]
            }
        )
        with self.assertRaisesRegex(DataError, "is ambiguous"):
            resolve_edges(ambiguous_terms)

    def load(self, text: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "courses.toml"
            path.write_text(text, encoding="utf-8")
            resolve_edges(load_chart(path).terms)

    def test_ambiguous_or_mistyped_names_are_rejected(self) -> None:
        group = '[[group]]\nname = "G"\nsubjects = ["A"]\n'
        term = '[[term]]\nname = "Fall"\n'
        course = '[[term.course]]\ncode = "A 1"\ntitle = "T"\ncredits = 3\n'
        later = '[[term]]\nname = "Spring"\n' + course.replace("A 1", "A 2")
        for text, message in (
            (group + term + course + term, "Fall: more than one term"),
            (group + group.replace('"A"', '"B"') + term, "G: more than one group"),
            (group + 'courses = ["A 9"]\n' + term + course, "no course has the code A 9"),
            (group + term + course + 'coreqs = ["A 1"]\n', "its own coreq"),
            (
                group + term + course + later + 'prereqs = ["A 1", "A 1"]\n',
                "A 1 is listed twice",
            ),
            (
                group + term + course + later + 'prereqs = ["A 1"]\ncoreqs = ["A 1"]\n',
                "A 1 is listed twice",
            ),
        ):
            with self.subTest(message), self.assertRaisesRegex(DataError, message):
                self.load(text)

    def test_repeat_suffixes_skip_real_course_codes(self) -> None:
        courses = [
            {"code": code, "title": "T", "credits": 3}
            for code in ("A 1", "A 1", "A 1-1")
        ]
        terms = load_terms({"term": [{"name": "Fall", "course": courses}]})
        self.assertEqual(
            [course.node_id for course in terms[0].courses], ["A 1-2", "A 1-3", "A 1-1"]
        )


if __name__ == "__main__":
    unittest.main()
