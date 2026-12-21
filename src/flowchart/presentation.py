"""Per-chart presentation settings, kept apart from the course data."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
import re
import tomllib
from typing import Any

from .models import Chart, DataError, Group
from .theme import DARK_PALETTE

LIMIT_NAMES = ("crossings", "tangles", "detour", "clearance")
ENTRY_SIDES = ("top", "right", "bottom", "left")
ORDER_HEADER = "[order]\n"
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass(frozen=True)
class Presentation:
    colors: Mapping[str, str] = field(default_factory=dict)
    limits: Mapping[str, float] = field(default_factory=dict)
    order: Mapping[str, Sequence[str]] = field(default_factory=dict)
    dark_colors: Mapping[str, str] = field(default_factory=dict)
    weights: Mapping[str, int] = field(default_factory=dict)
    entries: Mapping[str, str] = field(default_factory=dict)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_weight(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_hex(value: object) -> bool:
    return isinstance(value, str) and HEX_COLOR.fullmatch(value) is not None


def _is_texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def load_presentation(path: Path) -> Presentation:
    """Parse and validate a TOML layout file."""
    with path.open("rb") as file:
        data = tomllib.load(file)
    checks = {
        "colors": (lambda v: v == "white" or _is_hex(v), '"white" or "#rrggbb"'),
        "dark_colors": (_is_hex, '"#rrggbb"'),
        "limits": (_is_number, "a number"),
        "weights": (_is_weight, "a positive whole number"),
        "entries": (lambda v: v in ENTRY_SIDES, "top, right, bottom, or left"),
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


def _recolor(groups: Sequence[Group], presentation: Presentation) -> tuple[Group, ...]:
    """Apply group colors, making sure each has one readable dark version."""
    names = {group.name for group in groups}
    for table in ("colors", "dark_colors"):
        for name in getattr(presentation, table):
            if name not in names:
                raise DataError(f"{table}: unknown group {name}")

    result = []
    dark_by_color: dict[str, str | None] = {}
    for group in groups:
        color = presentation.colors.get(group.name, group.color).lower()
        if color == "#ffffff":
            color = "white"
        dark = presentation.dark_colors.get(group.name)
        if color == "white" and dark is not None:
            raise DataError(f"dark_colors: {group.name} is white, like the page")
        if color != "white" and color not in DARK_PALETTE and dark is None:
            raise DataError(f"colors: {group.name} needs a dark_colors entry")
        # SVG styles match on the light fill, so it can have only one dark one.
        if dark_by_color.setdefault(color, dark) != dark:
            raise DataError(
                f"dark_colors: {group.name} shares a color with another group,"
                " so their dark colors must match"
            )
        result.append(replace(group, color=color, dark_color=dark))
    return tuple(result)


def _resolve_links(
    chart: Chart, table: str, settings: Mapping[str, Any]
) -> dict[tuple[str, str], Any]:
    """Turn "SOURCE -> TARGET" keys into pairs, checking each is a requisite."""
    requisites = {
        (code, course.node_id)
        for term in chart.terms
        for course in term.courses
        for code in course.prereqs + course.coreqs
    }
    links = {}
    for key, value in settings.items():
        source, _, target = key.partition(" -> ")
        if (source, target) not in requisites:
            raise DataError(f"{table}: {key} is not a requisite in the chart")
        links[source, target] = value
    return links


def apply_presentation(chart: Chart, presentation: Presentation) -> Chart:
    """Recolor groups, reorder courses, and adjust links; unlisted courses go last."""
    groups = _recolor(chart.groups, presentation)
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
    return Chart(
        groups,
        tuple(terms),
        weights=_resolve_links(chart, "weights", presentation.weights),
        entries=_resolve_links(chart, "entries", presentation.entries),
    )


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
