"""TOML parsing, schema validation, and requisite edge resolution."""

from collections import Counter
from collections.abc import Sequence
from pathlib import Path
import tomllib

from .models import Chart, Course, DataError, Edge, Group, Instructor, Term
from .theme import PALETTE

# Fields each table may hold: name -> (expected type, required).
DATA_FIELDS = {"group": ("tables", False), "term": ("tables", False)}
GROUP_FIELDS = {
    "name": ("text", True),
    "subjects": ("texts", False),
    "courses": ("texts", False),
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
                _check_table(
                    raw_instructor, INSTRUCTOR_FIELDS, f"{course_where} instructor"
                )


def load_groups(data: dict) -> tuple[Group, ...]:
    """Parse groups, assigning palette colors in order."""
    raw_groups = data.get("group", [])
    if len(raw_groups) > len(PALETTE):
        raise DataError(f"at most {len(PALETTE)} groups are supported")
    seen: dict[str, str] = {}
    groups = []
    names: set[str] = set()
    for raw_group, color in zip(raw_groups, PALETTE):
        name = raw_group["name"]
        if name in names:
            raise DataError(f"{name}: more than one group has this name")
        names.add(name)
        subjects = tuple(raw_group.get("subjects", []))
        courses = tuple(raw_group.get("courses", []))
        if not subjects and not courses:
            raise DataError(f"{name}: list subjects or courses")
        for member in subjects + courses:
            if member in seen:
                raise DataError(f"{member} is in both {seen[member]} and {name}")
            seen[member] = name
        groups.append(Group(name, subjects, courses, color))
    return tuple(groups)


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
    names: set[str] = set()

    for term_index, raw_term in enumerate(raw_terms):
        if raw_term["name"] in names:
            raise DataError(f"{raw_term['name']}: more than one term has this name")
        names.add(raw_term["name"])
        courses: list[Course] = []
        for raw_course in raw_term.get("course", []):
            code = raw_course["code"]
            node_id = code
            # Suffix node IDs when the same course code appears more than once,
            # skipping any that are another course's code.
            while code_counts[code] > 1 and node_id in code_counts:
                occurrences[code] += 1
                node_id = f"{code}-{occurrences[code]}"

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


def load_chart(path: Path) -> Chart:
    """Parse and validate TOML course data."""
    with path.open("rb") as file:
        data = tomllib.load(file)
    validate_data(data)
    chart = Chart(load_groups(data), tuple(load_terms(data)))
    for term in chart.terms:
        for course in term.courses:
            chart.group_of(course)
    codes = {course.code for term in chart.terms for course in term.courses}
    for group in chart.groups:
        for code in group.courses:
            if code not in codes:
                raise DataError(f"{group.name}: no course has the code {code}")
    return chart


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
    if matches[0] is course:
        raise DataError(f"{course.code}: course is its own {kind}")
    return matches[0]


def resolve_edges(terms: Sequence[Term]) -> list[Edge]:
    """Validate course requisites and resolve them into graph edges."""
    courses_by_code: dict[str, list[Course]] = {}
    for term in terms:
        for course in term.courses:
            courses_by_code.setdefault(course.code, []).append(course)

    edges: list[Edge] = []
    for term in terms:
        for course in term.courses:
            for code, count in Counter(course.prereqs + course.coreqs).items():
                if count > 1:
                    raise DataError(f"{course.code}: requisite {code} is listed twice")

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
