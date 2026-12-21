"""Per-chart presentation settings, kept apart from the course data."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
import tomllib

from .models import Chart, DataError

LIMIT_NAMES = ("crossings", "tangles", "detour", "clearance")
ORDER_HEADER = "[order]\n"


@dataclass(frozen=True)
class Presentation:
    colors: Mapping[str, str] = field(default_factory=dict)
    limits: Mapping[str, float] = field(default_factory=dict)
    order: Mapping[str, Sequence[str]] = field(default_factory=dict)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def load_presentation(path: Path) -> Presentation:
    """Parse and validate a TOML layout file."""
    with path.open("rb") as file:
        data = tomllib.load(file)
    checks = {
        "colors": (lambda v: isinstance(v, str), "a string"),
        "limits": (_is_number, "a number"),
        "order": (_is_texts, "a list of strings"),
    }
    for table, values in data.items():
        if table not in checks:
            raise DataError(f"unknown table {table}")
        if not isinstance(values, dict):
            raise DataError(f"{table} must be a table")
        is_valid, description = checks[table]
        for key, value in values.items():
            if table == "limits" and key not in LIMIT_NAMES:
                raise DataError(f"limits: unknown limit {key}")
            if not is_valid(value):
                raise DataError(f"{table}: {key} must be {description}")
    return Presentation(**data)


def apply_presentation(chart: Chart, presentation: Presentation) -> Chart:
    """Recolor groups and reorder courses; unlisted courses go last."""
    group_names = {group.name for group in chart.groups}
    for name in presentation.colors:
        if name not in group_names:
            raise DataError(f"colors: unknown group {name}")
    term_names = {term.name for term in chart.terms}
    for name in presentation.order:
        if name not in term_names:
            raise DataError(f"order: unknown term {name}")

    terms = []
    for term in chart.terms:
        listed = presentation.order.get(term.name, ())
        position = {node_id: index for index, node_id in enumerate(listed)}
        if len(position) != len(listed):
            raise DataError(f"order: {term.name} lists a course twice")
        unknown = set(position) - {course.node_id for course in term.courses}
        if unknown:
            raise DataError(
                f"order: {term.name} has no {', '.join(sorted(unknown))}"
            )
        courses = sorted(
            term.courses, key=lambda c: position.get(c.node_id, len(position))
        )
        terms.append(replace(term, courses=tuple(courses)))
    groups = tuple(
        replace(group, color=presentation.colors.get(group.name, group.color))
        for group in chart.groups
    )
    return Chart(groups, tuple(terms))


def _toml_quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def replace_order(text: str, order: Mapping[str, Sequence[str]]) -> str:
    """Rewrite the trailing [order] table of a layout file, keeping the rest."""
    head, header, tail = text.partition(ORDER_HEADER)
    if not header or any(line.startswith("[") for line in tail.splitlines()):
        raise DataError("[order] must be the last table in the layout file")
    lines = []
    for term_name, node_ids in order.items():
        lines.append(f"{_toml_quote(term_name)} = [")
        lines.extend(f"    {_toml_quote(node_id)}," for node_id in node_ids)
        lines.append("]")
    return head + header + "\n".join(lines) + "\n"
