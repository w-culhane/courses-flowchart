"""Command-line interface for generating course flowcharts."""

import argparse
from collections.abc import Sequence
import json
from pathlib import Path
import sys
import tomllib

from .dot import render_dot
from .json_export import build_layout_json
from .loader import load_chart, resolve_edges
from .models import DataError
from .svg import style_svg
from .theme import CELL_PADDING, CHAR_ASPECT, MAX_TITLE_WIDTH


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flowchart",
        description="Generate a Graphviz course flowchart from TOML course data.",
    )
    parser.add_argument(
        "--char-aspect",
        type=float,
        default=CHAR_ASPECT,
        help="Glyph width / point-size ratio used to estimate cell widths.",
    )
    parser.add_argument(
        "--cell-padding",
        type=int,
        default=CELL_PADDING,
        help="HTML table cell padding in points.",
    )
    parser.add_argument(
        "--max-title-width",
        type=int,
        default=MAX_TITLE_WIDTH,
        help="Maximum title characters per line before wrapping.",
    )
    parser.add_argument(
        "--ranksep",
        type=float,
        default=0.75,
        help="Horizontal spacing between term columns in inches.",
    )
    parser.add_argument(
        "--nodesep",
        type=float,
        default=0.32,
        help="Vertical spacing between courses in inches.",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Use compact cards (code + credits over title) for web JSON layout.",
    )
    parser.add_argument(
        "--no-legend",
        action="store_true",
        help="Omit the Graphviz legend (used for web JSON layout).",
    )
    parser.add_argument(
        "--style-svg",
        action="store_true",
        help="Read Cairo SVG from stdin and inject adaptive dark-mode CSS.",
    )
    parser.add_argument(
        "--to-json",
        type=Path,
        metavar="COURSES.toml",
        help="Read Graphviz -Tjson from stdin and write clean layout JSON.",
    )
    parser.add_argument("courses", nargs="?", type=Path, help="Path to COURSES.toml")
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.style_svg:
        sys.stdout.write(style_svg(sys.stdin.read()))
        return

    if args.to_json is not None:
        try:
            chart = load_chart(args.to_json)
        except (DataError, tomllib.TOMLDecodeError) as error:
            sys.exit(f"{args.to_json}: {error}")
        dot_json = json.load(sys.stdin)
        chart_name = args.to_json.stem.removeprefix("courses_")
        payload = build_layout_json(
            chart_name,
            chart,
            dot_json,
            char_aspect=args.char_aspect,
            cell_padding=args.cell_padding,
            max_title_width=args.max_title_width,
            compact=args.compact,
        )
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return

    if args.courses is None:
        parser.error("COURSES.toml is required")

    try:
        chart = load_chart(args.courses)
        edges = resolve_edges(chart.terms)
    except (DataError, tomllib.TOMLDecodeError) as error:
        sys.exit(f"{args.courses}: {error}")

    graph_name = args.courses.stem.removeprefix("courses_")
    sys.stdout.write(
        render_dot(
            graph_name,
            chart,
            edges,
            char_aspect=args.char_aspect,
            cell_padding=args.cell_padding,
            max_title_width=args.max_title_width,
            ranksep=args.ranksep,
            nodesep=args.nodesep,
            include_legend=not args.no_legend,
            compact=args.compact,
        )
    )
