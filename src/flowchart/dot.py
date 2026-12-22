"""Graphviz DOT rendering for course flowcharts."""

from collections.abc import Mapping, Sequence
import html

from .layout import (
    BusNode,
    RoutedEdge,
    bundle_edges,
    course_title_lines,
    font_sizes,
    isolated_group_edges,
    repeats_term_labels,
    term_label_id,
)
from .models import Chart, Course, Edge, Group, Term
from .theme import (
    BORDER_COLOR,
    CELL_PADDING,
    CHAR_ASPECT,
    EDGE_COLOR,
    LINE_PALETTE,
    MAX_TITLE_WIDTH,
    MUTED_TEXT_COLOR,
    TEXT_COLOR,
)


ENTRY_PORTS = {"top": "n", "right": "e", "bottom": "s", "left": "w"}


def dot_quote(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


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
    code, instructor, credits_text = header
    code_fs, title_fs, meta_fs = font_sizes(compact)
    title_lines, instr_w, extra = course_title_lines(
        header,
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
        f"{html.escape(credits_text)}</FONT></TD>"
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
    table = _box_table(
        header,
        course.title,
        color,
        char_aspect=char_aspect,
        cell_padding=cell_padding,
        max_title_width=max_title_width,
        compact=compact,
    )
    return f"<{table}>"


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


def _render_legend(groups: tuple[Group, ...], edges: Sequence[Edge]) -> str:
    """Render the legend as an HTML-like graph label below the chart.

    The sample box spans every row and the groups wrap across them, so every
    part is a similar height and none is stretched. Only line types in use appear.
    """
    arrows = []
    if any(not edge.is_coreq for edge in edges):
        arrows.append(
            f'<FONT COLOR="{EDGE_COLOR}">&#9472;&#9472;&#9472;&#9472;&#9472;&#9654;</FONT>'
            f' <FONT COLOR="{TEXT_COLOR}">prerequisite</FONT>'
        )
    if any(edge.is_coreq for edge in edges):
        arrows.append(
            f'<FONT COLOR="{EDGE_COLOR}">&#8211; &#8211; &#8211;&#9654;</FONT>'
            f' <FONT COLOR="{TEXT_COLOR}">corequisite</FONT>'
        )
    # A single group needs no key.
    show_groups = len(groups) > 1
    span = 2 if show_groups or len(arrows) > 1 else 1
    sample = _box_table(("Code", "Instructor", "Credits"), "Title", "white", wrap=False)
    spacer = f'<TD ROWSPAN="{span}" WIDTH="24"></TD>'
    rows: list[list[str]] = [[] for _ in range(span)]
    rows[0] += [f'<TD ROWSPAN="{span}" VALIGN="MIDDLE">{sample}</TD>', spacer]
    height = span if len(arrows) == 1 else 1
    for row, arrow in zip(rows, arrows):
        row.append(
            f'<TD ROWSPAN="{height}" ALIGN="LEFT" VALIGN="MIDDLE">{arrow}</TD>'
        )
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
    # Wrap with a top spacer row so the legend sits cleanly below the chart.
    outer = (
        '<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0">'
        '<TR><TD HEIGHT="14"><FONT POINT-SIZE="1"> </FONT></TD></TR>'
        f"<TR><TD>{inner}</TD></TR>"
        "</TABLE>"
    )
    return f"    labelloc=b; labeljust=l; fontsize=13;\n    label=<{outer}>;"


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


def _render_term_labels(terms: Sequence[Term]) -> str:
    if not terms:
        return ""
    positions = ("top", "bottom") if repeats_term_labels(terms) else ("top",)
    lines: list[str] = []
    for position in positions:
        group = dot_quote(f"term labels ({position})")
        chain = " -> ".join(
            dot_quote(term_label_id(term, position)) for term in terms
        )
        lines.append(f'    {{node [shape=none,margin="0.06,0.14",group={group}];')
        # Invisible links hold the labels in a straight row. Drawn, they would
        # look like requisites.
        lines.append("        edge [style=invis, weight=100];")
        lines.append(f"        {chain};")
        lines.append("    }")
        for term in terms:
            label = _term_header_label(term, show_credits=(position == "top"))
            lines.append(
                f"    {dot_quote(term_label_id(term, position))} [label=<{label}>];"
            )
    return "\n".join(lines)


def _render_rank_groups(
    terms: Sequence[Term],
    bus_nodes: Sequence[BusNode] = (),
    *,
    chain_courses: bool = True,
) -> str:
    if not terms:
        return ""
    bus_by_term: dict[int, list[str]] = {}
    for bus_node in bus_nodes:
        bus_by_term.setdefault(bus_node.term_index, []).append(bus_node.node_id)

    repeated = repeats_term_labels(terms)
    lines = ["    {node [shape=none,margin=0];"]
    for term_index, term in enumerate(terms):
        rank_nodes = [
            term_label_id(term, "top"),
            *(c.node_id for c in term.courses),
            *bus_by_term.get(term_index, ()),
        ]
        if repeated:
            rank_nodes.append(term_label_id(term, "bottom"))
        members = " ".join(f"{dot_quote(node_id)};" for node_id in rank_nodes)
        lines.append(f"        {{rank=same; {members}}}")
    lines.append("    }")
    # Flat edges within a rank place tail above head in rankdir=LR. Chaining each
    # term's courses steers them toward the order given, below the term header
    # (and, on larger charts, above the footer). Graphviz may still swap a few
    # neighbors to avoid crossings. Junctions float freely between the labels.
    lines.append("    {edge [style=invis];")
    for term_index, term in enumerate(terms):
        top = term_label_id(term, "top")
        ends = [term_label_id(term, "bottom")] if repeated else []
        course_ids = [course.node_id for course in term.courses]
        free_ids = [*bus_by_term.get(term_index, ())]
        if not chain_courses:
            course_ids, free_ids = [], course_ids + free_ids
        chains = [[top, *course_ids, *ends]]
        chains += [[top, node_id, *ends] for node_id in free_ids]
        for chain in chains:
            if len(chain) > 1:
                lines.append(f"        {' -> '.join(map(dot_quote, chain))};")
    lines.append("    }")
    return "\n".join(lines)


def _line_colors(chart: Chart, bus_nodes: Sequence[BusNode]) -> dict[str, str]:
    """Map each line's starting node to its color, set by the source course's group."""
    colors = {
        course.node_id: LINE_PALETTE.get(chart.color_of(course), (EDGE_COLOR,))[0]
        for term in chart.terms
        for course in term.courses
    }
    return colors | {bus.node_id: colors[bus.source_id] for bus in bus_nodes}


def _render_bus_nodes(
    bus_nodes: Sequence[BusNode], line_colors: Mapping[str, str]
) -> str:
    if not bus_nodes:
        return ""
    lines = ["    // Edge-bundling branch junctions"]
    for bus_node in bus_nodes:
        color = line_colors[bus_node.node_id]
        attrs = (
            'shape=point, label="", width=0.08, height=0.08,'
            f' color="{color}", fillcolor="{color}"'
        )
        lines.append(f"    {dot_quote(bus_node.node_id)} [{attrs}];")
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
            lines.append(f"    {dot_quote(course.node_id)} [label={label}];")
        term_blocks.append("\n".join(lines))
    return "\n\n".join(term_blocks)


def _render_edges(
    edges: Sequence[RoutedEdge],
    line_colors: Mapping[str, str],
    *,
    pin_entries: bool = True,
) -> str:
    lines = [
        "    // Prerequisites (solid) and corequisites (dashed)",
        f'    edge [color="{EDGE_COLOR}", penwidth=1.4, arrowsize=0.75];',
    ]
    for edge in edges:
        attrs: list[str] = []
        color = line_colors[edge.source_id]
        if color != EDGE_COLOR:
            attrs.append(f'color="{color}"')
        if edge.is_coreq:
            attrs.append("style=dashed")
        if edge.is_trunk:
            attrs.append("arrowhead=none")
        if edge.weight != 1:
            attrs.append(f"weight={edge.weight}")
        if pin_entries and edge.entry is not None:
            attrs.append(f"headport={ENTRY_PORTS[edge.entry]}")
        attr_str = f" [{', '.join(attrs)}]" if attrs else ""
        lines.append(
            f"    {dot_quote(edge.source_id)} -> {dot_quote(edge.target_id)}{attr_str};"
        )
    return "\n".join(lines)


def _render_isolated_group_edges(chart: Chart, edges: Sequence[Edge]) -> str:
    affinity_edges = isolated_group_edges(chart, edges)
    if not affinity_edges:
        return ""
    lines = [
        "    // Invisible group affinity for isolated courses",
        "    {edge [style=invis];",
    ]
    for source_id, target_id in affinity_edges:
        lines.append(f"        {dot_quote(source_id)} -> {dot_quote(target_id)};")
    lines.append("    }")
    return "\n".join(lines)


def render_dot(
    graph_name: str,
    chart: Chart,
    edges: Sequence[Edge],
    *,
    char_aspect: float = CHAR_ASPECT,
    cell_padding: int = CELL_PADDING,
    max_title_width: int = MAX_TITLE_WIDTH,
    ranksep: float = 0.75,
    nodesep: float = 0.32,
    include_legend: bool = True,
    compact: bool = False,
    chain_courses: bool = True,
) -> str:
    """Render the validated course graph in Graphviz DOT format.

    Courses are steered toward their order within each term unless
    chain_courses is false, which leaves the order to Graphviz. Compact charts
    ignore entry sides, which are chosen for the standard box sizes.
    """
    bus_nodes, routed_edges = bundle_edges(chart, edges)
    line_colors = _line_colors(chart, bus_nodes)
    sections = [
        f"    ranksep={ranksep}; nodesep={nodesep}; rankdir=LR; splines=spline;"
        " outputorder=edgesfirst; mclimit=100;",
        _render_legend(chart.groups, edges) if include_legend else "",
        _render_term_labels(chart.terms),
        _render_rank_groups(chart.terms, bus_nodes, chain_courses=chain_courses),
        _render_course_nodes(
            chart,
            char_aspect=char_aspect,
            cell_padding=cell_padding,
            max_title_width=max_title_width,
            compact=compact,
        ),
        _render_bus_nodes(bus_nodes, line_colors),
        _render_edges(routed_edges, line_colors, pin_entries=not compact),
        _render_isolated_group_edges(chart, edges),
    ]
    body = "\n\n".join(section for section in sections if section)
    return f"digraph {dot_quote(graph_name)} {{\n{body}\n}}\n"
