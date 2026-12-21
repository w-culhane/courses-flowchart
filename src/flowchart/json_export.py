"""Convert Graphviz -Tjson geometry and course metadata into web layout JSON."""

from .layout import (
    BUS_NODE_PREFIX,
    course_title_lines,
    font_sizes,
    term_label_id,
    use_dual_timeline,
)
from .models import Chart
from .theme import DARK_CANVAS, DARK_PALETTE, LINE_PALETTE

JSON_CANVAS_PAD = 8.0


def _spline_path_d(
    points: list[list[float]], tx: float, ty_top: float, *, continue_path: bool = False
) -> str:
    """Convert Graphviz cubic Bezier control points into an SVG path 'd' string."""
    if not points:
        return ""
    pts = [(round(x + tx, 2), round(ty_top - y, 2)) for x, y in points]
    prefix = "L" if continue_path else "M"
    chunks = [f"{prefix} {pts[0][0]} {pts[0][1]}"]
    idx = 1
    while idx + 2 < len(pts):
        p1, p2, p3 = pts[idx], pts[idx + 1], pts[idx + 2]
        chunks.append(f"C {p1[0]} {p1[1]} {p2[0]} {p2[1]} {p3[0]} {p3[1]}")
        idx += 3
    while idx < len(pts):
        chunks.append(f"L {pts[idx][0]} {pts[idx][1]}")
        idx += 1
    return " ".join(chunks)


def _join_spline_segments(
    segments: list[list[list[float]]], tx: float, ty_top: float
) -> str:
    parts: list[str] = []
    for seg_index, points in enumerate(segments):
        part = _spline_path_d(points, tx, ty_top, continue_path=seg_index > 0)
        if part:
            parts.append(part)
    return " ".join(parts)


def _polygon_points(
    points: list[list[float]], tx: float, ty_top: float
) -> str:
    return " ".join(
        f"{round(x + tx, 2)},{round(ty_top - y, 2)}" for x, y in points
    )


def node_rect(obj: dict) -> tuple[float, float, float, float]:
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

    dual = use_dual_timeline(chart.terms)
    positions = ("top", "bottom") if dual else ("top",)

    terms_out = []
    term_node_names: set[str] = set()
    for term in chart.terms:
        headers = []
        for position in positions:
            node_name = term_label_id(term, position)
            term_node_names.add(node_name)
            obj = by_name[node_name]
            gx0, gy0, gx1, gy1 = node_rect(obj)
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

    code_fs, title_fs, meta_fs = font_sizes(compact)
    courses_out = []
    for term in chart.terms:
        for course in term.courses:
            obj = by_name[course.node_id]
            gx0, gy0, gx1, gy1 = node_rect(obj)
            group = chart.group_of(course)
            header = (course.code, course.instructor_label, str(course.credits))
            title_lines, _, _ = course_title_lines(
                header,
                course.title,
                wrap=True,
                char_aspect=char_aspect,
                cell_padding=cell_padding,
                max_title_width=max_title_width,
                code_font_size=code_fs,
                title_font_size=title_fs,
                meta_font_size=meta_fs,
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
    bus_trunks: dict[str, tuple[str, list[list[list[float]]]]] = {}
    pending_course_edges: list[tuple[str, str, bool, list[list[list[float]]], str]] = []

    for edge in dot_json.get("edges", []):
        if edge.get("style") == "invis":
            continue
        draw_ops = edge.get("_draw_", [])
        hdraw_ops = edge.get("_hdraw_", [])
        spline_ops = [op for op in draw_ops if op.get("op") in ("b", "B")]
        arrow_ops = [op for op in hdraw_ops if op.get("op") in ("P", "p")]
        if not spline_ops:
            continue

        point_lists = [op["points"] for op in spline_ops]
        arrow_str = (
            _polygon_points(arrow_ops[0]["points"], tx, ty_top)
            if arrow_ops
            else ""
        )
        tail_name = by_gvid[edge["tail"]]["name"]
        head_name = by_gvid[edge["head"]]["name"]

        if tail_name in term_node_names and head_name in term_node_names:
            d_str = " ".join(
                _spline_path_d(points, tx, ty_top) for points in point_lists
            )
            timeline_edges_out.append({"d": d_str, "arrow": arrow_str})
        elif head_name.startswith(BUS_NODE_PREFIX):
            bus_trunks[head_name] = (tail_name, point_lists)
        else:
            pending_course_edges.append(
                (
                    tail_name,
                    head_name,
                    edge.get("style") == "dashed",
                    point_lists,
                    arrow_str,
                )
            )

    course_group = {c["id"]: c["group"] for c in courses_out}
    junction_groups: dict[str, tuple[str, str]] = {}

    for tail_name, head_name, is_coreq, point_lists, arrow_str in pending_course_edges:
        if tail_name.startswith(BUS_NODE_PREFIX):
            chain_segments = [point_lists]
            visited_buses = [tail_name]
            cur = tail_name
            while cur.startswith(BUS_NODE_PREFIX) and cur in bus_trunks:
                parent, parent_points = bus_trunks[cur]
                chain_segments.append(parent_points)
                cur = parent
                if cur.startswith(BUS_NODE_PREFIX):
                    visited_buses.append(cur)
            chain_segments.reverse()
            flat_segments = [pts for seg in chain_segments for pts in seg]
            origin = cur
            d_str = _join_spline_segments(flat_segments, tx, ty_top)
            target_group = course_group.get(head_name, "")
            for bus_id in visited_buses:
                junction_groups.setdefault(bus_id, (origin, target_group))
        else:
            origin = tail_name
            d_str = " ".join(
                _spline_path_d(points, tx, ty_top) for points in point_lists
            )
        edges_out.append(
            {
                "from": origin,
                "to": head_name,
                "is_coreq": is_coreq,
                "d": d_str,
                "arrow": arrow_str,
            }
        )

    junctions_out = []
    for bus_id, (origin, target_group) in junction_groups.items():
        obj = by_name.get(bus_id)
        if obj is None or "pos" not in obj:
            continue
        bx, by = (float(v) for v in obj["pos"].split(","))
        junctions_out.append(
            {
                "from": origin,
                "group": target_group,
                "x": round(bx + tx, 2),
                "y": round(ty_top - by, 2),
            }
        )

    # Lines from groups without line colors use the page's neutral color.
    groups_out = [
        {
            "name": g.name,
            "color": g.color,
            "dark_color": g.dark_color or DARK_PALETTE.get(g.color, DARK_CANVAS),
            "line_color": LINE_PALETTE.get(g.color, (None, None))[0],
            "dark_line_color": LINE_PALETTE.get(g.color, (None, None))[1],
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
        "junctions": junctions_out,
    }
