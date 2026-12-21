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

Courses are colored by group, listed in the legend in order:

    [[group]]
    name = "Chemical engineering"
    subjects = ["ECHM", "EBIO"]

    [[group]]
    name = "Computer architecture"
    courses = ["ECE 506", "ECE 563"]

A group takes whole subjects (the code before the space), single courses,
or both; a course listed by code joins that group rather than its
subject's. Every course must fall in one group.
Groups take palette colors in order unless they set color (any Graphviz
color, such as "white" or "#e0e0e0").
Instructors render as given initial and family name ("R. Anderson"); an
empty list renders as "N/A". Prereqs are drawn solid and must come from an
earlier term, unless listed in exceptions. Coreqs are drawn dashed and may
come from the same or an earlier term. Term credit totals are computed.
"""

from collections import Counter
from dataclasses import dataclass
import argparse
import html
import json
from pathlib import Path
import re
import sys
import textwrap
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
    "#e0e0e0",  # gray
    "#f3cfb3",  # vermillion
    "#cce9f8",  # sky blue
)

# Matching dark fills for adaptive SVG rendering on dark backgrounds.
DARK_PALETTE = {
    "#b3d5e8": "#163245",  # blue
    "#fae2b3": "#422e0c",  # orange
    "#b3e2d5": "#133b31",  # bluish green
    "#f0d7e5": "#3d2134",  # reddish purple
    "#fbf7c6": "#3d380e",  # yellow
    "#e0e0e0": "#242424",  # gray
    "#f3cfb3": "#442414",  # vermillion
    "#cce9f8": "#18384a",  # sky blue
}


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
    """Parse groups, assigning palette colors in order."""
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
# glyphs are half an em wide; JSON web layouts override this via --char-aspect.
CHAR_ASPECT = 0.5
CODE_FONT_SIZE = 13
TITLE_FONT_SIZE = 13
META_FONT_SIZE = 11
CELL_PADDING = 4
MAX_TITLE_WIDTH = 28

TEXT_COLOR = "#111111"
MUTED_TEXT_COLOR = "#444444"
BORDER_COLOR = "#555555"
EDGE_COLOR = "#555555"
TIMELINE_COLOR = "#777777"


def _char_width(point_size: float, char_aspect: float = CHAR_ASPECT) -> float:
    return point_size * char_aspect


def _text_cell_width(
    text: str,
    point_size: float,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
) -> float:
    return _char_width(point_size, char_aspect) * len(text) + 2 * cell_padding + 1


def _wrap_title(title: str, max_width: int) -> list[str]:
    """Wrap long course titles into balanced lines."""
    if len(title) <= max_width:
        return [title]
    initial = textwrap.wrap(title, width=max_width, break_long_words=False)
    target_lines = len(initial)
    if target_lines <= 1:
        return initial
    # Narrow the wrap width as far as possible without adding another line so
    # multi-line titles look visually balanced rather than ragged.
    longest_word = max(len(word) for word in title.split())
    for width in range(max(longest_word, len(title) // target_lines), max_width):
        wrapped = textwrap.wrap(title, width=width, break_long_words=False)
        if len(wrapped) <= target_lines:
            return wrapped
    return initial


def _course_title_lines(
    header: tuple[str, str, str],
    title: str,
    *,
    wrap: bool = True,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
    max_title_width: int = MAX_TITLE_WIDTH,
    code_font_size: int = CODE_FONT_SIZE,
    title_font_size: int = TITLE_FONT_SIZE,
    meta_font_size: int = META_FONT_SIZE,
) -> tuple[list[str], float, float]:
    code, instructor, credits = header
    code_w = _text_cell_width(code, code_font_size, char_aspect, cell_padding)
    instr_w = (
        _text_cell_width(instructor, meta_font_size, char_aspect, cell_padding)
        if instructor
        else 0.0
    )
    credits_w = _text_cell_width(credits, meta_font_size, char_aspect, cell_padding)
    header_w = code_w + instr_w + credits_w

    # Don't wrap a title that already fits within the header's natural width.
    header_title_chars = int(
        (header_w - 2 * cell_padding - 1)
        / _char_width(title_font_size, char_aspect)
    )
    wrap_limit = max(max_title_width, header_title_chars)
    title_lines = _wrap_title(title, wrap_limit) if wrap else [title]

    title_w = max(
        _text_cell_width(line, title_font_size, char_aspect, cell_padding)
        for line in title_lines
    )
    return title_lines, instr_w, title_w - header_w


def _box_table(
    header: tuple[str, str, str],
    title: str,
    color: str,
    *,
    wrap: bool = True,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
    max_title_width: int = MAX_TITLE_WIDTH,
    compact: bool = False,
) -> str:
    """Render a course box: code, instructor and credits over the title.

    Graphviz spreads a wide title's extra width over every header cell, which
    leaves the code and credits cells padded out. Instead, the instructor cell
    is given that extra width so the other two fit their text.
    """
    code, instructor, credits = header
    code_fs = 12 if compact else CODE_FONT_SIZE
    title_fs = 12 if compact else TITLE_FONT_SIZE
    meta_fs = 11 if compact else META_FONT_SIZE
    eff_header = (code, "" if compact else instructor, credits)
    title_lines, instr_w, extra = _course_title_lines(
        eff_header,
        title,
        wrap=wrap,
        char_aspect=char_aspect,
        cell_padding=cell_padding,
        max_title_width=max_title_width,
        code_font_size=code_fs,
        title_font_size=title_fs,
        meta_font_size=meta_fs,
    )
    title_html = "<BR/>".join(html.escape(line) for line in title_lines)

    if compact:
        return (
            f'<TABLE BORDER="1" COLOR="{BORDER_COLOR}" CELLBORDER="0" COLUMNS="*"'
            f' ROWS="*" CELLSPACING="0" CELLPADDING="{cell_padding}" BGCOLOR="{color}">'
            "<TR>"
            f'<TD><FONT POINT-SIZE="{code_fs}" COLOR="{TEXT_COLOR}">'
            f"<B>{html.escape(code)}</B></FONT></TD>"
            f'<TD><FONT POINT-SIZE="{meta_fs}" COLOR="{MUTED_TEXT_COLOR}">'
            f"{html.escape(credits)} cr</FONT></TD>"
            "</TR>"
            f'<TR><TD COLSPAN="2"><FONT POINT-SIZE="{title_fs}" COLOR="{TEXT_COLOR}">'
            f"{title_html}</FONT></TD></TR>"
            f'<TR><TD COLSPAN="2"><FONT POINT-SIZE="10" COLOR="{MUTED_TEXT_COLOR}">'
            f"{html.escape(instructor)}</FONT></TD></TR>"
            "</TABLE>"
        )

    width = f' WIDTH="{round(instr_w + extra)}"' if extra > 0 else ""
    return (
        f'<TABLE BORDER="1" COLOR="{BORDER_COLOR}" CELLBORDER="0" COLUMNS="*"'
        f' ROWS="*" CELLSPACING="0" CELLPADDING="{cell_padding}" BGCOLOR="{color}">'
        "<TR>"
        f'<TD><FONT POINT-SIZE="{code_fs}" COLOR="{TEXT_COLOR}">'
        f"<B>{html.escape(code)}</B></FONT></TD>"
        f'<TD{width}><FONT POINT-SIZE="{meta_fs}" COLOR="{MUTED_TEXT_COLOR}">'
        f"{html.escape(instructor)}</FONT></TD>"
        f'<TD><FONT POINT-SIZE="{meta_fs}" COLOR="{MUTED_TEXT_COLOR}">'
        f"{html.escape(credits)}</FONT></TD>"
        "</TR>"
        f'<TR><TD COLSPAN="3"><FONT POINT-SIZE="{title_fs}" COLOR="{TEXT_COLOR}">'
        f"{title_html}</FONT></TD></TR>"
        "</TABLE>"
    )


def format_course_label(
    course: Course,
    color: str,
    *,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
    max_title_width: int = MAX_TITLE_WIDTH,
    compact: bool = False,
) -> str:
    header = (course.code, course.instructor_label, str(course.credits))
    return (
        f"<{_box_table(header, course.title, color, char_aspect=char_aspect, cell_padding=cell_padding, max_title_width=max_title_width, compact=compact)}>"
    )


def _legend_swatch(color: str) -> str:
    """Render a fixed-size square color swatch that won't stretch with row height."""
    return (
        '<TD VALIGN="MIDDLE">'
        f'<TABLE BORDER="1" COLOR="{BORDER_COLOR}" CELLBORDER="0" CELLSPACING="0"'
        f' CELLPADDING="0" BGCOLOR="{color}">'
        '<TR><TD WIDTH="14" HEIGHT="14" FIXEDSIZE="TRUE">'
        '<FONT POINT-SIZE="1"> </FONT></TD></TR>'
        "</TABLE></TD>"
    )


def _render_legend(groups: tuple[Group, ...]) -> str:
    """Render the legend as an HTML-like graph label below the chart.

    The sample box spans every row and the groups wrap across them, so every
    part is a similar height and none is stretched.
    """
    arrows = [
        (
            f'<FONT COLOR="{EDGE_COLOR}">&#9472;&#9472;&#9472;&#9472;&#9472;&#9654;</FONT>'
            f' <FONT COLOR="{TEXT_COLOR}">prerequisite</FONT>'
        ),
        (
            f'<FONT COLOR="{EDGE_COLOR}">&#8211; &#8211; &#8211;&#9654;</FONT>'
            f' <FONT COLOR="{TEXT_COLOR}">corequisite</FONT>'
        ),
    ]
    # A single group needs no key.
    show_groups = len(groups) > 1
    span = len(arrows)
    sample = _box_table(("Code", "Instructor", "Credits"), "Title", "white", wrap=False)
    spacer = f'<TD ROWSPAN="{span}" WIDTH="24"></TD>'
    rows = [[f'<TD ALIGN="LEFT" VALIGN="MIDDLE">{arrow}</TD>'] for arrow in arrows]
    rows[0][:0] = [f'<TD ROWSPAN="{span}" VALIGN="MIDDLE">{sample}</TD>', spacer]
    if show_groups:
        rows[0].append(spacer)
        per_row = -(-len(groups) // span)
        for index, group in enumerate(groups):
            rows[index // per_row].append(
                _legend_swatch(group.color)
                + f'<TD ALIGN="LEFT" VALIGN="MIDDLE">'
                f'<FONT COLOR="{TEXT_COLOR}">{html.escape(group.name)}</FONT></TD>'
                '<TD WIDTH="12"></TD>'
            )
    body = "".join(f"<TR>{''.join(cells)}</TR>" for cells in rows)
    inner = f'<TABLE BORDER="0" CELLSPACING="4" CELLPADDING="2">{body}</TABLE>'
    # Wrap with a top spacer row so the legend sits cleanly below the timeline.
    outer = (
        '<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0">'
        '<TR><TD HEIGHT="14"><FONT POINT-SIZE="1"> </FONT></TD></TR>'
        f"<TR><TD>{inner}</TD></TR>"
        "</TABLE>"
    )
    return f"    labelloc=b; labeljust=l; fontsize=13;\n    label=<{outer}>;"


def _term_label_id(term: Term, position: str) -> str:
    return f"{term.name} ({position})"


def _term_header_label(term: Term, *, show_credits: bool = True) -> str:
    if show_credits:
        rows = [
            f'<TR><TD><FONT POINT-SIZE="16" COLOR="{TEXT_COLOR}">'
            f"<B>{html.escape(term.name)}</B></FONT></TD></TR>",
            f'<TR><TD><FONT POINT-SIZE="12" COLOR="{MUTED_TEXT_COLOR}">'
            f"{term.total_credits} credits</FONT></TD></TR>",
        ]
    else:
        rows = [
            f'<TR><TD><FONT POINT-SIZE="14" COLOR="{MUTED_TEXT_COLOR}">'
            f"<B>{html.escape(term.name)}</B></FONT></TD></TR>"
        ]
    return (
        '<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1">'
        f"{''.join(rows)}</TABLE>"
    )


def _use_dual_timeline(terms: list[Term]) -> bool:
    """Repeat term labels at top and bottom when a chart is tall or wide."""
    return len(terms) >= 6 or any(len(term.courses) >= 5 for term in terms)


def _render_term_timeline(terms: list[Term]) -> str:
    if not terms:
        return ""
    positions = ("top", "bottom") if _use_dual_timeline(terms) else ("top",)
    lines: list[str] = []
    for position in positions:
        group = dot_quote(f"timeline ({position})")
        chain = " -> ".join(
            dot_quote(_term_label_id(term, position)) for term in terms
        )
        lines.append(f"    {{node [shape=none,margin=0.06,group={group}];")
        lines.append(
            f'        edge [color="{TIMELINE_COLOR}", arrowsize=0.7, penwidth=1.2, weight=100];'
        )
        lines.append(f"        {chain};")
        lines.append("    }")
        for term in terms:
            label = _term_header_label(term, show_credits=(position == "top"))
            lines.append(
                f"    {dot_quote(_term_label_id(term, position))} [label=<{label}>];"
            )
    return "\n".join(lines)


def _render_rank_groups(terms: list[Term]) -> str:
    if not terms:
        return ""
    dual = _use_dual_timeline(terms)
    lines = ["    {node [shape=none,margin=0];"]
    for term in terms:
        rank_nodes = [_term_label_id(term, "top"), *(c.node_id for c in term.courses)]
        if dual:
            rank_nodes.append(_term_label_id(term, "bottom"))
        members = " ".join(f"{dot_quote(node_id)};" for node_id in rank_nodes)
        lines.append(f"        {{rank=same; {members}}}")
    lines.append("    }")
    # Flat edges within a rank place tail above head in rankdir=LR, pinning
    # term headers cleanly above (and, on larger charts, below) the courses.
    lines.append("    {edge [style=invis];")
    for term in terms:
        top = dot_quote(_term_label_id(term, "top"))
        bottom = dot_quote(_term_label_id(term, "bottom"))
        if dual and not term.courses:
            lines.append(f"        {top} -> {bottom};")
            continue
        for course in term.courses:
            node = dot_quote(course.node_id)
            if dual:
                lines.append(f"        {top} -> {node} -> {bottom};")
            else:
                lines.append(f"        {top} -> {node};")
    lines.append("    }")
    return "\n".join(lines)


def _render_course_nodes(
    chart: Chart,
    *,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
    max_title_width: int = MAX_TITLE_WIDTH,
    compact: bool = False,
) -> str:
    term_blocks: list[str] = []
    for term in chart.terms:
        lines = [f"    // {term.name}"]
        for course in term.courses:
            label = format_course_label(
                course,
                chart.color_of(course),
                char_aspect=char_aspect,
                cell_padding=cell_padding,
                max_title_width=max_title_width,
                compact=compact,
            )
            # Nodes sharing a group are kept in straight chains where possible.
            group = (
                f"group={dot_quote(chart.group_of(course).name)}, "
                if chart.groups
                else ""
            )
            lines.append(f"    {dot_quote(course.node_id)} [{group}label={label}];")
        term_blocks.append("\n".join(lines))
    return "\n\n".join(term_blocks)


def _render_edges(edges: list[Edge]) -> str:
    lines = [
        "    // Prerequisites (solid) and corequisites (dashed)",
        f'    edge [color="{EDGE_COLOR}", penwidth=1.1, arrowsize=0.75];',
    ]
    for edge in edges:
        style = " [style=dashed]" if edge.is_coreq else ""
        lines.append(
            f"    {dot_quote(edge.source_id)} -> {dot_quote(edge.target_id)}{style};"
        )
    return "\n".join(lines)


def render_dot(
    graph_name: str,
    chart: Chart,
    edges: list[Edge],
    *,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
    max_title_width: int = MAX_TITLE_WIDTH,
    ranksep: float = 0.8,
    nodesep: float = 0.32,
    include_legend: bool = True,
    compact: bool = False,
) -> str:
    """Render the validated course graph in Graphviz DOT format."""
    terms = list(chart.terms)
    sections = [
        f"    ranksep={ranksep}; nodesep={nodesep}; rankdir=LR; splines=spline;"
        " outputorder=edgesfirst; mclimit=10;",
        _render_legend(chart.groups) if include_legend else "",
        _render_term_timeline(terms),
        _render_rank_groups(terms),
        _render_course_nodes(
            chart,
            char_aspect=char_aspect,
            cell_padding=cell_padding,
            max_title_width=max_title_width,
            compact=compact,
        ),
        _render_edges(edges),
    ]
    body = "\n\n".join(section for section in sections if section)
    return f"digraph {dot_quote(graph_name)} {{\n{body}\n}}\n"


JSON_CANVAS_PAD = 12.0


def _spline_path_d(
    points: list[list[float]], tx: float, ty_top: float
) -> str:
    """Convert Graphviz cubic Bezier control points into an SVG path 'd' string."""
    if not points:
        return ""
    pts = [(round(x + tx, 2), round(ty_top - y, 2)) for x, y in points]
    chunks = [f"M {pts[0][0]} {pts[0][1]}"]
    idx = 1
    while idx + 2 < len(pts):
        p1, p2, p3 = pts[idx], pts[idx + 1], pts[idx + 2]
        chunks.append(f"C {p1[0]} {p1[1]} {p2[0]} {p2[1]} {p3[0]} {p3[1]}")
        idx += 3
    while idx < len(pts):
        chunks.append(f"L {pts[idx][0]} {pts[idx][1]}")
        idx += 1
    return " ".join(chunks)


def _polygon_points(
    points: list[list[float]], tx: float, ty_top: float
) -> str:
    return " ".join(
        f"{round(x + tx, 2)},{round(ty_top - y, 2)}" for x, y in points
    )


def _node_rect(obj: dict) -> tuple[float, float, float, float]:
    """Return (gx0, gy0, gx1, gy1) in Graphviz coordinates for a layout node."""
    for op in obj.get("_ldraw_", []):
        if op.get("op") in ("P", "p") and op.get("points"):
            xs = [pt[0] for pt in op["points"]]
            ys = [pt[1] for pt in op["points"]]
            return min(xs), min(ys), max(xs), max(ys)
    cx, cy = (float(v) for v in obj["pos"].split(","))
    half_w = float(obj["width"]) * 36.0
    half_h = float(obj["height"]) * 36.0
    return cx - half_w, cy - half_h, cx + half_w, cy + half_h


def build_layout_json(
    chart_name: str,
    chart: Chart,
    dot_json: dict,
    *,
    char_aspect: float = 0.62,
    cell_padding: int = 5,
    max_title_width: int = 21,
    compact: bool = True,
) -> dict:
    """Combine TOML course metadata with Graphviz -Tjson geometry."""
    bb = [float(v) for v in dot_json["bb"].split(",")]
    bb_x0, bb_y0, bb_x1, bb_y1 = bb
    tx = JSON_CANVAS_PAD - bb_x0
    ty_top = bb_y1 + JSON_CANVAS_PAD
    canvas_w = round(bb_x1 - bb_x0 + 2 * JSON_CANVAS_PAD, 2)
    canvas_h = round(bb_y1 - bb_y0 + 2 * JSON_CANVAS_PAD, 2)

    objects = dot_json.get("objects", [])
    by_name: dict[str, dict] = {}
    by_gvid: dict[int, dict] = {}
    for obj in objects:
        if "_gvid" in obj:
            by_gvid[obj["_gvid"]] = obj
        if "pos" in obj and "name" in obj:
            by_name[obj["name"]] = obj

    dual = _use_dual_timeline(list(chart.terms))
    positions = ("top", "bottom") if dual else ("top",)

    terms_out = []
    term_node_names: set[str] = set()
    for term in chart.terms:
        headers = []
        for position in positions:
            node_name = _term_label_id(term, position)
            term_node_names.add(node_name)
            obj = by_name[node_name]
            gx0, gy0, gx1, gy1 = _node_rect(obj)
            headers.append(
                {
                    "position": position,
                    "show_credits": position == "top",
                    "x": round(gx0 + tx, 2),
                    "y": round(ty_top - gy1, 2),
                    "w": round(gx1 - gx0, 2),
                    "h": round(gy1 - gy0, 2),
                }
            )
        terms_out.append(
            {
                "name": term.name,
                "credits": term.total_credits,
                "headers": headers,
            }
        )

    courses_out = []
    for term in chart.terms:
        for course in term.courses:
            obj = by_name[course.node_id]
            gx0, gy0, gx1, gy1 = _node_rect(obj)
            group = chart.group_of(course)
            header = (
                course.code,
                "" if compact else course.instructor_label,
                f"{course.credits} cr" if compact else str(course.credits),
            )
            title_lines, _, _ = _course_title_lines(
                header,
                course.title,
                wrap=True,
                char_aspect=char_aspect,
                cell_padding=cell_padding,
                max_title_width=max_title_width,
                code_font_size=12 if compact else CODE_FONT_SIZE,
                title_font_size=12 if compact else TITLE_FONT_SIZE,
                meta_font_size=11 if compact else META_FONT_SIZE,
            )
            courses_out.append(
                {
                    "id": course.node_id,
                    "code": course.code,
                    "title": course.title,
                    "title_lines": title_lines,
                    "instructors": [
                        {"given": ins.given, "family": ins.family}
                        for ins in course.instructors
                    ],
                    "instructor_label": course.instructor_label,
                    "credits": course.credits,
                    "term": term.name,
                    "group": group.name,
                    "color": group.color,
                    "prereqs": list(course.prereqs),
                    "coreqs": list(course.coreqs),
                    "x": round(gx0 + tx, 2),
                    "y": round(ty_top - gy1, 2),
                    "w": round(gx1 - gx0, 2),
                    "h": round(gy1 - gy0, 2),
                }
            )

    edges_out = []
    timeline_edges_out = []
    for edge in dot_json.get("edges", []):
        if edge.get("style") == "invis":
            continue
        draw_ops = edge.get("_draw_", [])
        hdraw_ops = edge.get("_hdraw_", [])
        spline_ops = [op for op in draw_ops if op.get("op") in ("b", "B")]
        arrow_ops = [op for op in hdraw_ops if op.get("op") in ("P", "p")]
        if not spline_ops:
            continue

        d_str = " ".join(
            _spline_path_d(op["points"], tx, ty_top) for op in spline_ops
        )
        arrow_str = (
            _polygon_points(arrow_ops[0]["points"], tx, ty_top)
            if arrow_ops
            else ""
        )
        tail_name = by_gvid[edge["tail"]]["name"]
        head_name = by_gvid[edge["head"]]["name"]

        if tail_name in term_node_names and head_name in term_node_names:
            timeline_edges_out.append({"d": d_str, "arrow": arrow_str})
        else:
            edges_out.append(
                {
                    "from": tail_name,
                    "to": head_name,
                    "is_coreq": edge.get("style") == "dashed",
                    "d": d_str,
                    "arrow": arrow_str,
                }
            )

    groups_out = [
        {
            "name": g.name,
            "color": g.color,
            "dark_color": DARK_PALETTE.get(g.color, "#0e0e0e"),
        }
        for g in chart.groups
    ]

    return {
        "name": chart_name,
        "width": canvas_w,
        "height": canvas_h,
        "groups": groups_out,
        "terms": terms_out,
        "timeline_edges": timeline_edges_out,
        "courses": courses_out,
        "edges": edges_out,
    }


def _cairo_rgb(hex_color: str) -> str:
    value = hex_color.lstrip("#")
    parts = [
        f"{int(value[i : i + 2], 16) / 2.55:.6f}".rstrip("0").rstrip(".") + "%"
        for i in (0, 2, 4)
    ]
    return f"rgb({', '.join(parts)})"


def _svg_stylesheet() -> str:
    palette_rules = "\n".join(
        f'    .flowchart-chart path[fill="{_cairo_rgb(light)}"] {{ fill: {dark}; }}'
        for light, dark in DARK_PALETTE.items()
    )
    return (
        "<style>\n"
        "  .flowchart-chart { color-scheme: light dark; }\n"
        "  @media (prefers-color-scheme: dark) {\n"
        f'    .flowchart-chart g[fill="{_cairo_rgb(TEXT_COLOR)}"] {{ fill: #e8e8e8; }}\n'
        f'    .flowchart-chart g[fill="{_cairo_rgb(MUTED_TEXT_COLOR)}"] {{ fill: #a8a8a8; }}\n'
        f'    .flowchart-chart g[fill="{_cairo_rgb(EDGE_COLOR)}"] {{ fill: #999999; }}\n'
        f'    .flowchart-chart g[fill="{_cairo_rgb(TIMELINE_COLOR)}"] {{ fill: #909090; }}\n'
        f'    .flowchart-chart path[stroke="{_cairo_rgb(BORDER_COLOR)}"] {{ stroke: #7a7a7a; }}\n'
        f'    .flowchart-chart path[fill="{_cairo_rgb(BORDER_COLOR)}"] {{ fill: #7a7a7a; }}\n'
        f'    .flowchart-chart path[stroke="{_cairo_rgb(TIMELINE_COLOR)}"] {{ stroke: #6a6a6a; }}\n'
        f'    .flowchart-chart path[fill="{_cairo_rgb(TIMELINE_COLOR)}"] {{ fill: #6a6a6a; }}\n'
        f'    .flowchart-chart path[fill="{_cairo_rgb("#ffffff")}"] {{ fill: #0e0e0e; }}\n'
        f"{palette_rules}\n"
        "  }\n"
        "</style>\n"
    )


def style_svg(raw_svg: str) -> str:
    """Inject adaptive dark-mode CSS into Cairo SVG output."""
    return re.sub(
        r"(<svg\b[^>]*)(>)",
        lambda m: f'{m.group(1)} class="flowchart-chart"{m.group(2)}\n{_svg_stylesheet()}',
        raw_svg,
        count=1,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a Graphviz course flowchart from TOML course data."
    )
    parser.add_argument(
        "--char-aspect",
        type=float,
        default=CHAR_ASPECT,
        help="Glyph width / point-size ratio used to estimate cell widths.",
    )
    parser.add_argument(
        "--cell-padding",
        type=int,
        default=CELL_PADDING,
        help="HTML table cell padding in points.",
    )
    parser.add_argument(
        "--max-title-width",
        type=int,
        default=MAX_TITLE_WIDTH,
        help="Maximum title characters per line before wrapping.",
    )
    parser.add_argument(
        "--ranksep",
        type=float,
        default=0.8,
        help="Horizontal spacing between term columns in inches.",
    )
    parser.add_argument(
        "--nodesep",
        type=float,
        default=0.32,
        help="Vertical spacing between courses in inches.",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Use compact cards (code + credits over title) for web JSON layout.",
    )
    parser.add_argument(
        "--no-legend",
        action="store_true",
        help="Omit the Graphviz legend (used for web JSON layout).",
    )
    parser.add_argument(
        "--style-svg",
        action="store_true",
        help="Read Cairo SVG from stdin and inject adaptive dark-mode CSS.",
    )
    parser.add_argument(
        "--to-json",
        type=Path,
        metavar="COURSES.toml",
        help="Read Graphviz -Tjson from stdin and write clean layout JSON.",
    )
    parser.add_argument("courses", nargs="?", type=Path, help="Path to COURSES.toml")
    args = parser.parse_args()

    if args.style_svg:
        sys.stdout.write(style_svg(sys.stdin.read()))
        return

    if args.to_json is not None:
        try:
            chart = load_chart(args.to_json)
        except (DataError, tomllib.TOMLDecodeError) as error:
            sys.exit(f"{args.to_json}: {error}")
        dot_json = json.load(sys.stdin)
        chart_name = args.to_json.stem.removeprefix("courses_")
        payload = build_layout_json(
            chart_name,
            chart,
            dot_json,
            char_aspect=args.char_aspect,
            cell_padding=args.cell_padding,
            max_title_width=args.max_title_width,
            compact=args.compact,
        )
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return

    if args.courses is None:
        parser.error("COURSES.toml is required")

    try:
        chart = load_chart(args.courses)
        edges = resolve_edges(list(chart.terms))
    except (DataError, tomllib.TOMLDecodeError) as error:
        sys.exit(f"{args.courses}: {error}")

    graph_name = args.courses.stem.removeprefix("courses_")
    sys.stdout.write(
        render_dot(
            graph_name,
            chart,
            edges,
            char_aspect=args.char_aspect,
            cell_padding=args.cell_padding,
            max_title_width=args.max_title_width,
            ranksep=args.ranksep,
            nodesep=args.nodesep,
            include_legend=not args.no_legend,
            compact=args.compact,
        )
    )


if __name__ == "__main__":
    main()
