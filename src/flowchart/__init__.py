"""Generate a Graphviz course flowchart from TOML course data.

Usage: python3 -m flowchart --layout layout/courses_grad.toml \\
           data/courses_grad.toml > build/courses_grad.gv

Terms are listed in order, each with the courses taken that term:

    [[term]]
    name = "Fall 2022"

    [[term.course]]
    code = "ECHM 411R"
    title = "Chemical Engineering Design 1"
    instructors = [{ given = "Ryan", family = "Anderson" }]
    credits = 3
    prereqs = ["ECHM 321", "ECHM 322", "ECHM 323", "ECHM 328"]
    coreqs = ["EGEN 310R"]
    exceptions = ["ECHM 328"]

Courses are colored by group, listed in the legend in order:

    [[group]]
    name = "Chemical engineering"
    subjects = ["ECHM", "EBIO"]

    [[group]]
    name = "Computer architecture"
    courses = ["ECE 506", "ECE 563"]

A group takes whole subjects (the code before the space), single courses,
or both; a course listed by code joins that group rather than its
subject's. Every course must fall in one group, and every code listed must
match a course. Group and term names must be unique.
Instructors render as given initial and family name ("R. Anderson"); an
empty list renders as "N/A". Prereqs are drawn solid and must come from an
earlier term, unless listed in exceptions. Coreqs are drawn dashed and may
come from the same or an earlier term. Term credit totals are computed.

Presentation lives in a separate, optional layout file:

    [colors]                # "white" or "#rrggbb"; others follow the palette.
    "Other" = "white"
    "Computer architecture" = "#ffffe0"

    [dark_colors]           # Dark-mode fills; needed for colors of your own.
    "Computer architecture" = "#3a3a10"

    [limits]                # Enforced by "make check-layout".
    crossings = 45          # Most times lines may cross.
    tangles = 0             # Most needless crossings.
    detour = 0.9            # Most summed extra line length.
    clearance = 5           # Least points between a line and another box.

    [weights]               # Pull linked courses level; most links are 1 to 3.
    "ECHM 328 -> ECHM 411R" = 6

    [entries]               # Side of the target box where a line ends: top, right,
    "EGEN 310R -> ECHM 411R" = "top"    # bottom, or left. Not for compact charts.

    [order]                 # Top to bottom; rewritten by "make tune".
    "Fall 2022" = ["ECHM 328", "ECHM 411R"]

Lines take a darker shade of the color of the course they start from; those from
white or custom-colored groups are gray.

Order is a strong hint that Graphviz may bend; unlisted courses go last.
"""

from .dot import format_course_label, render_dot
from .json_export import build_layout_json
from .loader import load_chart, load_groups, load_terms, resolve_edges, validate_data
from .models import Chart, Course, DataError, Edge, Group, Instructor, Term
from .svg import style_svg

__all__ = [
    "Chart",
    "Course",
    "DataError",
    "Edge",
    "Group",
    "Instructor",
    "Term",
    "build_layout_json",
    "format_course_label",
    "load_chart",
    "load_groups",
    "load_terms",
    "render_dot",
    "resolve_edges",
    "style_svg",
    "validate_data",
]
