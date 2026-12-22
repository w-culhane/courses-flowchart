"""Shade alternate term columns behind a chart, from its Graphviz geometry."""

from .json_export import node_rect
from .layout import term_label_id
from .models import Chart
from .theme import BAND_COLOR

BAND_PAD = 8.0  # Space in points below the lowest box or label.


def term_columns(chart: Chart, dot_json: dict) -> list[tuple[float, float]]:
    """Split the chart's width into one column per term, midway between boxes."""
    rects = {
        obj["name"]: node_rect(obj)
        for obj in dot_json.get("objects", [])
        if "pos" in obj
    }
    extents = []
    for term in chart.terms:
        names = [term_label_id(term, "top"), *(c.node_id for c in term.courses)]
        boxes = [rects[name] for name in names]
        extents.append((min(box[0] for box in boxes), max(box[2] for box in boxes)))
    left, _, right, _ = (float(v) for v in dot_json["bb"].split(","))
    cuts = [(a[1] + b[0]) / 2 for a, b in zip(extents, extents[1:])]
    return list(zip([left, *cuts], [*cuts, right]))


def term_bands(chart: Chart, dot_json: dict) -> str:
    """Draw every other term column as an xdot string for Graphviz's _background.

    The bands reach from the top of the chart to just above the legend.
    """
    bottom = min(
        node_rect(obj)[1] for obj in dot_json.get("objects", []) if "pos" in obj
    )
    bottom -= BAND_PAD
    top = float(dot_json["bb"].split(",")[3])
    color = f"{len(BAND_COLOR)} -{BAND_COLOR}"
    return " ".join(
        f"c {color} C {color} P 4 {x0:.2f} {bottom:.2f} {x1:.2f} {bottom:.2f}"
        f" {x1:.2f} {top:.2f} {x0:.2f} {top:.2f}"
        for x0, x1 in term_columns(chart, dot_json)[1::2]
    )
