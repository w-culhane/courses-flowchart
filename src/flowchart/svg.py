"""Adaptive dark-mode CSS injection for Cairo SVG output."""

import re

from .theme import (
    BORDER_COLOR,
    DARK_PALETTE,
    EDGE_COLOR,
    MUTED_TEXT_COLOR,
    TEXT_COLOR,
    TIMELINE_COLOR,
)


def _cairo_rgb(hex_color: str) -> str:
    value = hex_color.lstrip("#")
    parts = [
        f"{int(value[i : i + 2], 16) / 2.55:.6f}".rstrip("0").rstrip(".") + "%"
        for i in (0, 2, 4)
    ]
    return f"rgb({', '.join(parts)})"


def _svg_stylesheet() -> str:
    palette_rules = "\n".join(
        f'    .flowchart-chart path[fill="{_cairo_rgb(light)}"] {{ fill: {dark}; }}'
        for light, dark in DARK_PALETTE.items()
    )
    return (
        "<style>\n"
        "  .flowchart-chart { color-scheme: light dark; }\n"
        "  @media (prefers-color-scheme: dark) {\n"
        f'    .flowchart-chart g[fill="{_cairo_rgb(TEXT_COLOR)}"] {{ fill: #e8e8e8; }}\n'
        f'    .flowchart-chart g[fill="{_cairo_rgb(MUTED_TEXT_COLOR)}"] {{ fill: #a8a8a8; }}\n'
        f'    .flowchart-chart g[fill="{_cairo_rgb(EDGE_COLOR)}"] {{ fill: #999999; }}\n'
        f'    .flowchart-chart g[fill="{_cairo_rgb(TIMELINE_COLOR)}"] {{ fill: #909090; }}\n'
        f'    .flowchart-chart path[stroke="{_cairo_rgb(BORDER_COLOR)}"] {{ stroke: #7a7a7a; }}\n'
        f'    .flowchart-chart path[fill="{_cairo_rgb(BORDER_COLOR)}"] {{ fill: #7a7a7a; }}\n'
        f'    .flowchart-chart path[stroke="{_cairo_rgb(TIMELINE_COLOR)}"] {{ stroke: #6a6a6a; }}\n'
        f'    .flowchart-chart path[fill="{_cairo_rgb(TIMELINE_COLOR)}"] {{ fill: #6a6a6a; }}\n'
        f'    .flowchart-chart path[fill="{_cairo_rgb("#ffffff")}"] {{ fill: #0e0e0e; }}\n'
        f"{palette_rules}\n"
        "  }\n"
        "</style>\n"
    )


def style_svg(raw_svg: str) -> str:
    """Inject adaptive dark-mode CSS into Cairo SVG output."""
    styled, count = re.subn(
        r"(<svg\b[^>]*)(>)",
        lambda m: f'{m.group(1)} class="flowchart-chart"{m.group(2)}\n{_svg_stylesheet()}',
        raw_svg,
        count=1,
    )
    if not count:
        raise ValueError("input has no <svg> element")
    return styled
