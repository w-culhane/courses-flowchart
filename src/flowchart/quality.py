"""Measure how readable a rendered chart is from its Graphviz -Tjson geometry."""

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
import math

from .json_export import node_rect
from .layout import term_label_id
from .models import Chart

Point = tuple[float, float]
Rect = tuple[float, float, float, float]

SAMPLES_PER_CURVE = 16
CROWDING_CELL = 6.0
COMFORTABLE_CLEARANCE = 8.0


@dataclass(frozen=True)
class Quality:
    crossings: int  # Times two lines cross.
    tangles: int  # Repeat crossings, and crossings of lines sharing an endpoint.
    detour: float  # Summed extra line length, relative to straight lines.
    clearance: float  # Least distance in points from a line to an unrelated box.
    crowding: int  # Small grid cells that several lines pass through.
    height: float

    @property
    def score(self) -> float:
        """Weighted total for comparing layouts of one chart; lower is better."""
        return (
            self.crossings
            + 4 * self.tangles
            + 8 * self.detour
            + 3 * max(0.0, COMFORTABLE_CLEARANCE - self.clearance)
            + 0.15 * self.crowding
            + self.height / 100
        )

    def violations(self, limits: Mapping[str, float]) -> list[str]:
        """Describe each limit broken: clearance is a minimum, others maximums."""
        problems = []
        for name, limit in limits.items():
            value = getattr(self, name)
            if name == "clearance":
                if value < limit:
                    problems.append(f"{name} {value:.1f} is under {limit:g}")
            elif value > limit:
                problems.append(f"{name} {value:.4g} is over {limit:g}")
        return problems

    def __str__(self) -> str:
        return (
            f"{self.crossings} crossings, {self.tangles} tangles,"
            f" {self.detour:.2f} detour, {self.clearance:.1f} pt clearance"
        )


def _sample_edge(edge: dict) -> list[Point]:
    """Flatten an edge's Bezier curves into a polyline."""
    points: list[Point] = []
    for op in edge.get("_draw_", []):
        if op["op"] not in ("b", "B"):
            continue
        controls = op["points"]
        for start in range(0, len(controls) - 3, 3):
            curve = controls[start : start + 4]
            for step in range(SAMPLES_PER_CURVE):
                t = step / SAMPLES_PER_CURVE
                u = 1 - t
                weights = (u**3, 3 * u * u * t, 3 * u * t * t, t**3)
                points.append(
                    (
                        sum(w * p[0] for w, p in zip(weights, curve)),
                        sum(w * p[1] for w, p in zip(weights, curve)),
                    )
                )
        points.append((controls[-1][0], controls[-1][1]))
    return points


def _bounds(points: list[Point]) -> Rect:
    xs = [x for x, _ in points]
    ys = [y for _, y in points]
    return min(xs), min(ys), max(xs), max(ys)


def _overlaps(a: Rect, b: Rect) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _side(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def count_crossings(first: list[Point], second: list[Point]) -> int:
    """Count proper intersections between two polylines."""
    if not _overlaps(_bounds(first), _bounds(second)):
        return 0
    count = 0
    for a, b in zip(first, first[1:]):
        low, high = min(a[0], b[0]), max(a[0], b[0])
        for c, d in zip(second, second[1:]):
            if high < min(c[0], d[0]) or max(c[0], d[0]) < low:
                continue
            if (
                _side(a, b, c) * _side(a, b, d) < 0
                and _side(c, d, a) * _side(c, d, b) < 0
            ):
                count += 1
    return count


def _distance(point: Point, rect: Rect) -> float:
    dx = max(rect[0] - point[0], 0.0, point[0] - rect[2])
    dy = max(rect[1] - point[1], 0.0, point[1] - rect[3])
    return math.hypot(dx, dy)


def _detour(points: list[Point]) -> float:
    length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
    return length / max(1.0, math.dist(points[0], points[-1])) - 1


def measure(chart: Chart, dot_json: dict) -> Quality:
    """Measure requisite lines, ignoring the timeline and invisible edges."""
    names = {obj["_gvid"]: obj["name"] for obj in dot_json.get("objects", [])}
    course_ids = {course.node_id for term in chart.terms for course in term.courses}
    boxes = {
        obj["name"]: node_rect(obj)
        for obj in dot_json.get("objects", [])
        if obj["name"] in course_ids
    }
    labels = {
        term_label_id(term, position)
        for term in chart.terms
        for position in ("top", "bottom")
    }
    lines = []
    for edge in dot_json.get("edges", []):
        tail, head = names[edge["tail"]], names[edge["head"]]
        if edge.get("style") == "invis" or tail in labels:
            continue
        points = _sample_edge(edge)
        if points:
            lines.append((tail, head, points))

    crossings = tangles = 0
    for (tail_a, head_a, a), (tail_b, head_b, b) in combinations(lines, 2):
        count = count_crossings(a, b)
        crossings += count
        if tail_a == tail_b or head_a == head_b:
            tangles += count
        elif count > 1:
            tangles += count - 1

    clearance = min(
        (
            _distance(point, rect)
            for tail, head, points in lines
            for name, rect in boxes.items()
            if name not in (tail, head)
            for point in points
        ),
        default=math.inf,
    )

    cells: dict[tuple[int, int], set[int]] = {}
    for index, (_, _, points) in enumerate(lines):
        for x, y in points:
            cell = (int(x // CROWDING_CELL), int(y // CROWDING_CELL))
            cells.setdefault(cell, set()).add(index)

    return Quality(
        crossings=crossings,
        tangles=tangles,
        detour=sum(_detour(points) for _, _, points in lines),
        clearance=clearance,
        crowding=sum(len(members) - 1 for members in cells.values()),
        height=float(dot_json["bb"].split(",")[3]),
    )
