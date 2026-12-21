"""Shared text measurement, title wrapping, and timeline layout helpers."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
import re
import textwrap

from .models import Chart, Course, Edge, Term
from .theme import (
    CELL_PADDING,
    CHAR_ASPECT,
    CODE_FONT_SIZE,
    COMPACT_CODE_FONT_SIZE,
    COMPACT_META_FONT_SIZE,
    COMPACT_TITLE_FONT_SIZE,
    MAX_TITLE_WIDTH,
    META_FONT_SIZE,
    TITLE_FONT_SIZE,
)


NBSP = "\N{NO-BREAK SPACE}"


def font_sizes(compact: bool = False) -> tuple[int, int, int]:
    """Return (code, title, meta) point sizes for standard or compact cards."""
    if compact:
        return COMPACT_CODE_FONT_SIZE, COMPACT_TITLE_FONT_SIZE, COMPACT_META_FONT_SIZE
    return CODE_FONT_SIZE, TITLE_FONT_SIZE, META_FONT_SIZE


def char_width(point_size: float, char_aspect: float = CHAR_ASPECT) -> float:
    return point_size * char_aspect


def text_cell_width(
    text: str,
    point_size: float,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
) -> float:
    return char_width(point_size, char_aspect) * len(text) + 2 * cell_padding + 1


def wrap_title(title: str, max_width: int) -> list[str]:
    """Wrap long course titles into balanced lines, keeping parentheses whole."""
    if len(title) <= max_width:
        return [title]
    # textwrap does not break at no-break spaces, so they hold a phrase together.
    title = re.sub(
        r"\([^()]*\)",
        lambda m: m[0].replace(" ", NBSP) if len(m[0]) <= max_width else m[0],
        title,
    )
    return [line.replace(NBSP, " ") for line in _balanced_lines(title, max_width)]


def _balanced_lines(title: str, max_width: int) -> list[str]:
    initial = textwrap.wrap(title, width=max_width, break_long_words=False)
    target_lines = len(initial)
    if target_lines <= 1:
        return initial
    # Narrow the wrap width as far as possible without adding another line so
    # multi-line titles look visually balanced rather than ragged.
    longest_word = max(len(word) for word in title.split(" "))
    for width in range(max(longest_word, len(title) // target_lines), max_width):
        wrapped = textwrap.wrap(title, width=width, break_long_words=False)
        if len(wrapped) <= target_lines:
            return wrapped
    return initial


def course_title_lines(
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
    """Compute wrapped title lines, instructor width, and extra title width."""
    code, instructor, credits_text = header
    code_w = text_cell_width(code, code_font_size, char_aspect, cell_padding)
    instr_w = (
        text_cell_width(instructor, meta_font_size, char_aspect, cell_padding)
        if instructor
        else 0.0
    )
    credits_w = text_cell_width(credits_text, meta_font_size, char_aspect, cell_padding)
    header_w = code_w + instr_w + credits_w

    # Don't wrap a title that already fits within the header's natural width.
    header_title_chars = int(
        (header_w - 2 * cell_padding - 1)
        / char_width(title_font_size, char_aspect)
    )
    wrap_limit = max(max_title_width, header_title_chars)
    title_lines = wrap_title(title, wrap_limit) if wrap else [title]

    title_w = max(
        text_cell_width(line, title_font_size, char_aspect, cell_padding)
        for line in title_lines
    )
    return title_lines, instr_w, title_w - header_w


def term_label_id(term: Term, position: str) -> str:
    return f"{term.name} ({position})"


def use_dual_timeline(terms: Sequence[Term]) -> bool:
    """Repeat term labels at top and bottom when a chart is tall or wide."""
    return len(terms) >= 6 or any(len(term.courses) >= 5 for term in terms)


BUS_NODE_PREFIX = "__bus:"


@dataclass(frozen=True)
class BusNode:
    node_id: str
    term_index: int
    source_id: str


@dataclass(frozen=True)
class RoutedEdge:
    source_id: str
    target_id: str
    is_coreq: bool = False
    is_trunk: bool = False
    weight: int = 1
    entry: str | None = None  # Side of the target box to end at.


def bundle_edges(
    chart: Chart, edges: Sequence[Edge]
) -> tuple[list[BusNode], list[RoutedEdge]]:
    """Bundle multi-term fan-out edges sharing a source, type, and target subject.

    Creates trunk-and-branch junction nodes only where at least two outgoing
    branches split and the trunk spans at least two ranks, avoiding short stub
    junctions and inline beads. Multi-target fan-outs into the same term are
    placed two ranks ahead of their targets so sibling branches have runway to
    separate cleanly instead of crowding through a single inter-rank gap. Weights
    and entries set on the chart apply to the final stretch into the target.
    """
    by_id: dict[str, Course] = {
        course.node_id: course for term in chart.terms for course in term.courses
    }
    grouped: dict[tuple[str, bool, str, str], list[Edge]] = {}
    routed: list[RoutedEdge] = []
    bus_nodes: list[BusNode] = []

    for edge in edges:
        source = by_id[edge.source_id]
        target = by_id[edge.target_id]
        span = target.term_index - source.term_index
        if span < 2:
            routed.append(RoutedEdge(edge.source_id, edge.target_id, edge.is_coreq))
            continue
        if chart.groups:
            group = chart.group_of(target)
            group_name = group.name
            if len(group.subjects) <= 2:
                subkey = ""
            elif edge.is_coreq:
                subkey = "coreq"
            else:
                subkey = target.code.split()[0]
        else:
            group_name = ""
            subkey = target.code.split()[0]
        grouped.setdefault(
            (edge.source_id, edge.is_coreq, group_name, subkey), []
        ).append(edge)

    for (source_id, is_coreq, group_name, subject), group_edges in grouped.items():
        if len(group_edges) < 2:
            edge = group_edges[0]
            routed.append(
                RoutedEdge(edge.source_id, edge.target_id, edge.is_coreq, weight=3)
            )
            continue

        by_term: dict[int, list[Edge]] = {}
        for edge in group_edges:
            target_term = by_id[edge.target_id].term_index
            by_term.setdefault(target_term, []).append(edge)

        target_terms = sorted(by_term)
        kind = "coreq" if is_coreq else "prereq"
        bus_tag = f"{source_id}|{kind}|{group_name}|{subject}"

        prev_id = source_id
        prev_term = by_id[source_id].term_index
        for idx, target_term in enumerate(target_terms):
            targets = by_term[target_term]
            has_later = idx < len(target_terms) - 1
            if len(targets) == 1 and not has_later:
                target_id = targets[0].target_id
                weight = 3 if target_term - prev_term >= 2 else 1
                routed.append(
                    RoutedEdge(prev_id, target_id, is_coreq=is_coreq, weight=weight)
                )
                continue

            runway = 2 if len(targets) >= 2 else 1
            junction_term = target_term - runway
            if junction_term - prev_term < 2:
                for edge in targets:
                    weight = 3 if target_term - prev_term >= 2 else 1
                    routed.append(
                        RoutedEdge(
                            prev_id,
                            edge.target_id,
                            is_coreq=is_coreq,
                            weight=weight,
                        )
                    )
                continue

            junction_id = f"{BUS_NODE_PREFIX}{bus_tag}:r{junction_term}"
            bus_nodes.append(BusNode(junction_id, junction_term, source_id))
            routed.append(
                RoutedEdge(
                    prev_id, junction_id, is_coreq=is_coreq, is_trunk=True, weight=6
                )
            )
            for edge in targets:
                weight = 3 if target_term - junction_term >= 2 else 1
                routed.append(
                    RoutedEdge(
                        junction_id,
                        edge.target_id,
                        is_coreq=is_coreq,
                        weight=weight,
                    )
                )
            prev_id = junction_id
            prev_term = junction_term

    sources = {bus.node_id: bus.source_id for bus in bus_nodes}
    links = [(sources.get(e.source_id, e.source_id), e.target_id) for e in routed]
    routed = [
        replace(
            edge,
            weight=chart.weights.get(link, edge.weight),
            entry=chart.entries.get(link),
        )
        for link, edge in zip(links, routed)
    ]
    return bus_nodes, routed


def isolated_group_edges(chart: Chart, edges: Sequence[Edge]) -> list[tuple[str, str]]:
    """Link degree-0 courses to their nearest same-group peer in another term.

    Invisible affinity edges pull standalone courses into their subject band
    instead of letting Graphviz float them at the outer edge of the chart.
    """
    if not chart.groups:
        return []

    degree: dict[str, int] = {
        course.node_id: 0 for term in chart.terms for course in term.courses
    }
    for edge in edges:
        degree[edge.source_id] += 1
        degree[edge.target_id] += 1

    courses_by_group: dict[str, list[Course]] = {}
    for term in chart.terms:
        for course in term.courses:
            group_name = chart.group_of(course).name
            courses_by_group.setdefault(group_name, []).append(course)

    result: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for courses in courses_by_group.values():
        isolated = [course for course in courses if degree[course.node_id] == 0]
        if not isolated:
            continue
        connected = [course for course in courses if degree[course.node_id] > 0]
        for course in isolated:
            candidates = [
                peer for peer in connected if peer.term_index != course.term_index
            ] or [peer for peer in courses if peer.term_index != course.term_index]
            if not candidates:
                continue
            anchor = min(
                candidates,
                key=lambda peer: (
                    abs(peer.term_index - course.term_index),
                    0 if peer.term_index < course.term_index else 1,
                    -degree[peer.node_id],
                ),
            )
            pair = (
                (anchor.node_id, course.node_id)
                if anchor.term_index < course.term_index
                else (course.node_id, anchor.node_id)
            )
            if pair not in seen:
                seen.add(pair)
                result.append(pair)
    return result
