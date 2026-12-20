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
class Edge:
    source_id: str
    target_id: str
    is_coreq: bool = False


# Fields each table may hold: name -> (expected type, required).
DATA_FIELDS = {"term": ("tables", False)}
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
    for term_index, raw_term in enumerate(data.get("term", []), 1):
        term_where = str(raw_term.get("name", f"term {term_index}"))
        _check_table(raw_term, TERM_FIELDS, term_where)
        for course_index, raw_course in enumerate(raw_term.get("course", []), 1):
            code = raw_course.get("code", f"course {course_index}")
            course_where = f"{term_where}, {code}"
            _check_table(raw_course, COURSE_FIELDS, course_where)
            for raw_instructor in raw_course.get("instructors", []):
                _check_table(raw_instructor, INSTRUCTOR_FIELDS, f"{course_where} instructor")


def load_terms(path: Path) -> list[Term]:
    """Parse TOML course data into typed terms and courses with unique node IDs."""
    with path.open("rb") as file:
        data = tomllib.load(file)
    validate_data(data)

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


def format_course_label(course: Course) -> str:
    header_values = (course.code, course.instructor_label, str(course.credits))
    header_cells = "".join(f"<TD>{html.escape(value)}</TD>" for value in header_values)
    escaped_title = html.escape(course.title)
    return (
        '<<TABLE BORDER="3" CELLBORDER="2" CELLSPACING="0" CELLPADDING="4">'
        f"<TR>{header_cells}</TR>"
        f'<TR><TD COLSPAN="3">{escaped_title}</TD></TR>'
        "</TABLE>>"
    )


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


def _render_course_nodes(terms: list[Term]) -> str:
    term_blocks: list[str] = []
    for term in terms:
        lines = [f"    // {term.name}"]
        for course in term.courses:
            label = format_course_label(course)
            lines.append(f"    {dot_quote(course.node_id)} [label={label}];")
        term_blocks.append("\n".join(lines))
    return "\n\n".join(term_blocks)


def _render_edges(edges: list[Edge]) -> str:
    lines = ["    // Prerequisites (solid) and corequisites (dashed)"]
    for edge in edges:
        style = " [style=dashed]" if edge.is_coreq else ""
        lines.append(
            f"    {dot_quote(edge.source_id)} -> {dot_quote(edge.target_id)}{style};"
        )
    return "\n".join(lines)


def render_dot(graph_name: str, terms: list[Term], edges: list[Edge]) -> str:
    """Render the validated course graph in Graphviz DOT format."""
    sections = [
        "    ranksep=.75; rankdir=LR; concentrate=true; splines=ortho;",
        _render_term_timeline(terms),
        _render_rank_groups(terms),
        _render_course_nodes(terms),
        _render_edges(edges),
    ]
    body = "\n\n".join(section for section in sections if section)
    return f"digraph {dot_quote(graph_name)} {{\n{body}\n}}\n"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit((__doc__ or "").strip())

    path = Path(sys.argv[1])
    try:
        terms = load_terms(path)
        edges = resolve_edges(terms)
    except (DataError, tomllib.TOMLDecodeError) as error:
        sys.exit(f"{path}: {error}")

    graph_name = path.stem.removeprefix("courses_")
    sys.stdout.write(render_dot(graph_name, terms, edges))


if __name__ == "__main__":
    main()
