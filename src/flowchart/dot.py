"""Graphviz DOT rendering for course flowcharts."""

from collections.abc import Sequence
import html

from .layout import (
    course_title_lines,
    font_sizes,
    isolated_group_edges,
    term_label_id,
    use_dual_timeline,
)
from .models import Chart, Course, Edge, Group, Term
from .theme import (
    BORDER_COLOR,
    CELL_PADDING,
    CHAR_ASPECT,
    EDGE_COLOR,
    MAX_TITLE_WIDTH,
    MUTED_TEXT_COLOR,
    TEXT_COLOR,
    TIMELINE_COLOR,
)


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


def _render_term_timeline(terms: Sequence[Term]) -> str:
    if not terms:
        return ""
    positions = ("top", "bottom") if use_dual_timeline(terms) else ("top",)
    lines: list[str] = []
    for position in positions:
        group = dot_quote(f"timeline ({position})")
        chain = " -> ".join(
            dot_quote(term_label_id(term, position)) for term in terms
        )
        lines.append(f'    {{node [shape=none,margin="0.06,0.14",group={group}];')
        lines.append(
            f'        edge [color="{TIMELINE_COLOR}", arrowsize=0.7, penwidth=1.2, weight=100];'
        )
        lines.append(f"        {chain};")
        lines.append("    }")
        for term in terms:
            label = _term_header_label(term, show_credits=(position == "top"))
            lines.append(
                f"    {dot_quote(term_label_id(term, position))} [label=<{label}>];"
            )
    return "\n".join(lines)


def _render_rank_groups(terms: Sequence[Term]) -> str:
    if not terms:
        return ""
    dual = use_dual_timeline(terms)
    lines = ["    {node [shape=none,margin=0];"]
    for term in terms:
        rank_nodes = [term_label_id(term, "top"), *(c.node_id for c in term.courses)]
        if dual:
            rank_nodes.append(term_label_id(term, "bottom"))
        members = " ".join(f"{dot_quote(node_id)};" for node_id in rank_nodes)
        lines.append(f"        {{rank=same; {members}}}")
    lines.append("    }")
    # Flat edges within a rank place tail above head in rankdir=LR, pinning
    # term headers cleanly above (and, on larger charts, below) the courses.
    lines.append("    {edge [style=invis];")
    for term in terms:
        top = dot_quote(term_label_id(term, "top"))
        bottom = dot_quote(term_label_id(term, "bottom"))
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
            lines.append(f"    {dot_quote(course.node_id)} [label={label}];")
        term_blocks.append("\n".join(lines))
    return "\n\n".join(term_blocks)


def _render_edges(edges: Sequence[Edge]) -> str:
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
) -> str:
    """Render the validated course graph in Graphviz DOT format."""
    sections = [
        f"    ranksep={ranksep}; nodesep={nodesep}; rankdir=LR; splines=spline;"
        " outputorder=edgesfirst; mclimit=100;",
        _render_legend(chart.groups) if include_legend else "",
        _render_term_timeline(chart.terms),
        _render_rank_groups(chart.terms),
        _render_course_nodes(
            chart,
            char_aspect=char_aspect,
            cell_padding=cell_padding,
            max_title_width=max_title_width,
            compact=compact,
        ),
        _render_edges(edges),
        _render_isolated_group_edges(chart, edges),
    ]
    body = "\n\n".join(section for section in sections if section)
    return f"digraph {dot_quote(graph_name)} {{\n{body}\n}}\n"
