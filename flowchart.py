#!/usr/bin/env python3
"""Generate a Graphviz course flowchart from TOML course data.

Usage: flowchart.py COURSES.toml > COURSES.gv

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

Courses are coloured by group, listed in the legend in order:

    [[group]]
    name = "Chemical engineering"
    subjects = ["ECHM", "EBIO"]

    [[group]]
    name = "Computer architecture"
    courses = ["ECE 506", "ECE 563"]

A group takes whole subjects (the code before the space), single courses,
or both; a course listed by code joins that group rather than its
subject's. Every course must fall in one group.
Groups take palette colours in order unless they set color (any Graphviz
colour, such as "white" or "#e0e0e0").
Instructors render as given initial and family name ("R. Anderson"); an
empty list renders as "N/A". Prereqs are drawn solid and must come from an
earlier term, unless listed in exceptions. Coreqs are drawn dashed and may
come from the same or an earlier term. Term credit totals are computed.
"""

from collections import Counter
from dataclasses import dataclass
import html
from pathlib import Path
import sys
import tomllib


class DataError(Exception):
    """Raised when course data has invalid or inconsistent requisites."""


@dataclass(frozen=True)
class Instructor:
    given: str
    family: str

    @property
    def short_name(self) -> str:
        return f"{self.given[0]}. {self.family}"


@dataclass(frozen=True)
class Course:
    code: str
    title: str
    credits: int
    instructors: tuple[Instructor, ...]
    prereqs: tuple[str, ...]
    coreqs: tuple[str, ...]
    exceptions: tuple[str, ...]
    term_index: int
    node_id: str

    @property
    def instructor_label(self) -> str:
        if not self.instructors:
            return "N/A"
        return "/".join(instructor.short_name for instructor in self.instructors)


@dataclass(frozen=True)
class Term:
    name: str
    courses: tuple[Course, ...]

    @property
    def total_credits(self) -> int:
        return sum(course.credits for course in self.courses)


@dataclass(frozen=True)
class Group:
    name: str
    subjects: tuple[str, ...]
    courses: tuple[str, ...]
    color: str


@dataclass(frozen=True)
class Chart:
    groups: tuple[Group, ...]
    terms: tuple[Term, ...]

    def color_of(self, course: Course) -> str:
        return self.group_of(course).color if self.groups else "white"

    def group_of(self, course: Course) -> Group:
        """Find a course's group: by its code first, then by its subject."""
        for group in self.groups:
            if course.code in group.courses:
                return group
        subject = course.code.split()[0]
        for group in self.groups:
            if subject in group.subjects:
                return group
        raise DataError(f"{course.code}: course is in no group")


# Light fills (tints of the Okabe-Ito palette) that keep black text legible.
PALETTE = (
    "#b3d5e8",  # blue
    "#fae2b3",  # orange
    "#b3e2d5",  # bluish green
    "#f0d7e5",  # reddish purple
    "#fbf7c6",  # yellow
    "#e0e0e0",  # grey
    "#f3cfb3",  # vermillion
    "#cce9f8",  # sky blue
)


@dataclass(frozen=True)
class Edge:
    source_id: str
    target_id: str
    is_coreq: bool = False


# Fields each table may hold: name -> (expected type, required).
DATA_FIELDS = {"group": ("tables", False), "term": ("tables", False)}
GROUP_FIELDS = {
    "name": ("text", True),
    "subjects": ("texts", False),
    "courses": ("texts", False),
    "color": ("text", False),
}
TERM_FIELDS = {"name": ("text", True), "course": ("tables", False)}
COURSE_FIELDS = {
    "code": ("text", True),
    "title": ("text", True),
    "credits": ("count", True),
    "instructors": ("tables", False),
    "prereqs": ("texts", False),
    "coreqs": ("texts", False),
    "exceptions": ("texts", False),
}
INSTRUCTOR_FIELDS = {"given": ("text", True), "family": ("text", True)}

TYPE_CHECKS = {
    "text": (lambda v: isinstance(v, str) and v.strip() != "", "non-empty string"),
    "count": (
        lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0,
        "non-negative integer",
    ),
    "texts": (
        lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v),
        "list of strings",
    ),
    "tables": (
        lambda v: isinstance(v, list) and all(isinstance(x, dict) for x in v),
        "list of tables",
    ),
}


def _check_table(table: dict, fields: dict, where: str) -> None:
    unknown = sorted(set(table) - set(fields))
    if unknown:
        raise DataError(f"{where}: unknown key(s) {', '.join(unknown)}")
    for key, (kind, required) in fields.items():
        if key not in table:
            if required:
                raise DataError(f"{where}: missing {key}")
            continue
        is_valid, description = TYPE_CHECKS[kind]
        if not is_valid(table[key]):
            raise DataError(f"{where}: {key} must be a {description}")


def validate_data(data: dict) -> None:
    """Check that parsed TOML has only known fields, with the expected types."""
    _check_table(data, DATA_FIELDS, "top level")
    for group_index, raw_group in enumerate(data.get("group", []), 1):
        where = str(raw_group.get("name", f"group {group_index}"))
        _check_table(raw_group, GROUP_FIELDS, where)
    for term_index, raw_term in enumerate(data.get("term", []), 1):
        term_where = str(raw_term.get("name", f"term {term_index}"))
        _check_table(raw_term, TERM_FIELDS, term_where)
        for course_index, raw_course in enumerate(raw_term.get("course", []), 1):
            code = raw_course.get("code", f"course {course_index}")
            course_where = f"{term_where}, {code}"
            _check_table(raw_course, COURSE_FIELDS, course_where)
            for raw_instructor in raw_course.get("instructors", []):
                _check_table(raw_instructor, INSTRUCTOR_FIELDS, f"{course_where} instructor")


def load_groups(data: dict) -> tuple[Group, ...]:
    """Parse groups, assigning palette colours in order."""
    raw_groups = data.get("group", [])
    if len(raw_groups) > len(PALETTE):
        raise DataError(f"at most {len(PALETTE)} groups are supported")
    seen: dict[str, str] = {}
    groups = []
    for raw_group, color in zip(raw_groups, PALETTE):
        name = raw_group["name"]
        subjects = tuple(raw_group.get("subjects", []))
        courses = tuple(raw_group.get("courses", []))
        if not subjects and not courses:
            raise DataError(f"{name}: list subjects or courses")
        for member in subjects + courses:
            if member in seen:
                raise DataError(f"{member} is in both {seen[member]} and {name}")
            seen[member] = name
        groups.append(Group(name, subjects, courses, raw_group.get("color", color)))
    return tuple(groups)


def load_chart(path: Path) -> Chart:
    """Parse and validate TOML course data."""
    with path.open("rb") as file:
        data = tomllib.load(file)
    validate_data(data)
    chart = Chart(load_groups(data), tuple(load_terms(data)))
    for term in chart.terms:
        for course in term.courses:
            chart.group_of(course)
    return chart


def load_terms(data: dict) -> list[Term]:
    """Build typed terms and courses with unique node IDs."""

    raw_terms = data.get("term", [])
    code_counts = Counter(
        raw_course["code"]
        for raw_term in raw_terms
        for raw_course in raw_term.get("course", [])
    )

    occurrences: Counter[str] = Counter()
    terms: list[Term] = []

    for term_index, raw_term in enumerate(raw_terms):
        courses: list[Course] = []
        for raw_course in raw_term.get("course", []):
            code = raw_course["code"]
            occurrences[code] += 1
            # Suffix node IDs when the same course code appears more than once.
            node_id = code if code_counts[code] == 1 else f"{code}-{occurrences[code]}"

            instructors = tuple(
                Instructor(given=entry["given"], family=entry["family"])
                for entry in raw_course.get("instructors", [])
            )
            courses.append(
                Course(
                    code=code,
                    title=raw_course["title"],
                    credits=raw_course["credits"],
                    instructors=instructors,
                    prereqs=tuple(raw_course.get("prereqs", [])),
                    coreqs=tuple(raw_course.get("coreqs", [])),
                    exceptions=tuple(raw_course.get("exceptions", [])),
                    term_index=term_index,
                    node_id=node_id,
                )
            )
        terms.append(Term(name=raw_term["name"], courses=tuple(courses)))

    return terms


def _lookup_requisite(
    course: Course,
    target_code: str,
    kind: str,
    courses_by_code: dict[str, list[Course]],
) -> Course:
    matches = courses_by_code.get(target_code, [])
    if not matches:
        raise DataError(f"{course.code}: unknown {kind} {target_code}")
    if len(matches) > 1:
        raise DataError(f"{course.code}: {kind} {target_code} is ambiguous")
    return matches[0]


def resolve_edges(terms: list[Term]) -> list[Edge]:
    """Validate course requisites and resolve them into graph edges."""
    courses_by_code: dict[str, list[Course]] = {}
    for term in terms:
        for course in term.courses:
            courses_by_code.setdefault(course.code, []).append(course)

    edges: list[Edge] = []
    for term in terms:
        for course in term.courses:
            for code in course.exceptions:
                if code not in course.prereqs:
                    raise DataError(f"{course.code}: exception {code} is not a prereq")

            for code in course.prereqs:
                prereq = _lookup_requisite(course, code, "prereq", courses_by_code)
                is_earlier = prereq.term_index < course.term_index
                is_excepted = code in course.exceptions
                if not is_earlier and not is_excepted:
                    raise DataError(
                        f"{course.code}: prereq {code} is not from an earlier term"
                    )
                if is_earlier and is_excepted:
                    raise DataError(
                        f"{course.code}: exception {code} is unneeded;"
                        " the prereq is from an earlier term"
                    )
                edges.append(Edge(prereq.node_id, course.node_id, is_coreq=False))

            for code in course.coreqs:
                coreq = _lookup_requisite(course, code, "coreq", courses_by_code)
                if coreq.term_index > course.term_index:
                    raise DataError(f"{course.code}: coreq {code} is from a later term")
                edges.append(Edge(coreq.node_id, course.node_id, is_coreq=True))

    return edges


def dot_quote(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


# The charts use a monospaced font (Iosevka, set in the Makefile) whose
# glyphs are half an em wide: 7 points at Graphviz's default 14-point size.
CHAR_WIDTH = 7.0
CELL_PADDING = 4


def _text_cell_width(text: str) -> float:
    return CHAR_WIDTH * len(text) + 2 * CELL_PADDING + 1


def _box_table(header: tuple[str, str, str], title: str, color: str) -> str:
    """Render a course box: code, instructor and credits over the title.

    Graphviz spreads a wide title's extra width over every header cell, which
    leaves the code and credits cells padded out. Instead, the instructor cell
    is given that extra width so the other two fit their text.
    """
    code, instructor, credits = header
    extra = _text_cell_width(title) - sum(_text_cell_width(cell) for cell in header)
    width = (
        f' WIDTH="{round(_text_cell_width(instructor) + extra)}"' if extra > 0 else ""
    )
    return (
        '<TABLE BORDER="2" CELLBORDER="0" COLUMNS="*" ROWS="*" CELLSPACING="0"'
        f' CELLPADDING="{CELL_PADDING}" BGCOLOR="{color}">'
        f"<TR><TD>{html.escape(code)}</TD>"
        f"<TD{width}>{html.escape(instructor)}</TD>"
        f"<TD>{html.escape(credits)}</TD></TR>"
        f'<TR><TD COLSPAN="3">{html.escape(title)}</TD></TR>'
        "</TABLE>"
    )


def format_course_label(course: Course, color: str) -> str:
    header = (course.code, course.instructor_label, str(course.credits))
    return f"<{_box_table(header, course.title, color)}>"


CROSS_GROUP_COLOR = "gray55"


def _render_legend(groups: tuple[Group, ...]) -> str:
    """Render the legend as an HTML-like graph label below the chart.

    The sample box spans every row and the groups wrap across them, so every
    part is a similar height and none is stretched.
    """
    arrows = [
        "&#9472;&#9472;&#9472;&#9472;&#9472;&#9654; prerequisite",
        "&#8211; &#8211; &#8211;&#9654; corequisite",
    ]
    # A single group needs no key, and no arrow crosses groups.
    show_groups = len(groups) > 1
    if show_groups:
        arrows.append(
            f'<FONT COLOR="{CROSS_GROUP_COLOR}">&#9472;&#9472;&#9472;&#9472;&#9472;&#9654;</FONT>'
            " from another colour"
        )
    span = len(arrows)
    sample = _box_table(("Code", "Instructor", "Credits"), "Title", "white")
    spacer = f'<TD ROWSPAN="{span}" WIDTH="24"></TD>'
    rows = [[f'<TD ALIGN="LEFT">{arrow}</TD>'] for arrow in arrows]
    rows[0][:0] = [f'<TD ROWSPAN="{span}">{sample}</TD>', spacer]
    if show_groups:
        rows[0].append(spacer)
        per_row = -(-len(groups) // span)
        for index, group in enumerate(groups):
            rows[index // per_row].append(
                f'<TD BORDER="1" BGCOLOR="{group.color}" WIDTH="16" HEIGHT="16"></TD>'
                f'<TD ALIGN="LEFT">{html.escape(group.name)}</TD>'
                '<TD WIDTH="12"></TD>'
            )
    body = "".join(f"<TR>{''.join(cells)}</TR>" for cells in rows)
    table = f'<TABLE BORDER="0" CELLSPACING="4" CELLPADDING="2">{body}</TABLE>'
    return f"    labelloc=b; labeljust=l; fontsize=14;\n    label=<{table}>;"


def _render_term_timeline(terms: list[Term]) -> str:
    chain = " -> ".join(dot_quote(term.name) for term in terms)
    lines = [
        "    {node [shape=plaintext,fontsize=16];",
        f"        {chain};",
        "    }",
    ]
    for term in terms:
        lines.append(
            f'    {dot_quote(term.name)} [label="\\N\\n{term.total_credits} credits"];'
        )
    return "\n".join(lines)


def _render_rank_groups(terms: list[Term]) -> str:
    lines = ["    {node [shape=none,margin=0];"]
    for term in terms:
        rank_nodes = [term.name, *(course.node_id for course in term.courses)]
        members = " ".join(f"{dot_quote(node_id)};" for node_id in rank_nodes)
        lines.append(f"        {{rank=same; {members}}}")
    lines.append("    }")
    return "\n".join(lines)


def _render_course_nodes(chart: Chart) -> str:
    term_blocks: list[str] = []
    for term in chart.terms:
        lines = [f"    // {term.name}"]
        for course in term.courses:
            label = format_course_label(course, chart.color_of(course))
            # Nodes sharing a group are kept in straight chains where possible.
            group = (
                f"group={dot_quote(chart.group_of(course).name)}, "
                if chart.groups
                else ""
            )
            lines.append(f"    {dot_quote(course.node_id)} [{group}label={label}];")
        term_blocks.append("\n".join(lines))
    return "\n\n".join(term_blocks)


def _render_edges(chart: Chart, edges: list[Edge]) -> str:
    """Render requisites; those from another group are drawn grey."""
    group_names = {
        course.node_id: chart.group_of(course).name if chart.groups else ""
        for term in chart.terms
        for course in term.courses
    }
    lines = ["    // Prerequisites (solid) and corequisites (dashed)"]
    for edge in edges:
        attrs = []
        if edge.is_coreq:
            attrs.append("style=dashed")
        if group_names[edge.source_id] != group_names[edge.target_id]:
            attrs.append(f"color={CROSS_GROUP_COLOR}")
        style = f" [{','.join(attrs)}]" if attrs else ""
        lines.append(
            f"    {dot_quote(edge.source_id)} -> {dot_quote(edge.target_id)}{style};"
        )
    return "\n".join(lines)


def render_dot(graph_name: str, chart: Chart, edges: list[Edge]) -> str:
    """Render the validated course graph in Graphviz DOT format."""
    terms = list(chart.terms)
    sections = [
        "    ranksep=.75; rankdir=LR; splines=spline;",
        _render_legend(chart.groups),
        _render_term_timeline(terms),
        _render_rank_groups(terms),
        _render_course_nodes(chart),
        _render_edges(chart, edges),
    ]
    body = "\n\n".join(section for section in sections if section)
    return f"digraph {dot_quote(graph_name)} {{\n{body}\n}}\n"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit((__doc__ or "").strip())

    path = Path(sys.argv[1])
    try:
        chart = load_chart(path)
        edges = resolve_edges(list(chart.terms))
    except (DataError, tomllib.TOMLDecodeError) as error:
        sys.exit(f"{path}: {error}")

    graph_name = path.stem.removeprefix("courses_")
    sys.stdout.write(render_dot(graph_name, chart, edges))


if __name__ == "__main__":
    main()
