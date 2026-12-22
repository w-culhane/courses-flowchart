"""Command-line interface for generating course flowcharts."""

import argparse
from collections.abc import Sequence
import json
from pathlib import Path
import sys
import tomllib

from .bands import term_bands
from .dot import render_dot
from .json_export import build_layout_json
from .loader import load_chart, resolve_edges
from .models import Chart, DataError
from .presentation import Presentation, apply_presentation, load_presentation
from .quality import measure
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
        help="Read Cairo SVG from stdin and inject adaptive dark-mode CSS;"
        " COURSES.toml and --layout supply custom dark colors.",
    )
    parser.add_argument(
        "--to-json",
        type=Path,
        metavar="COURSES.toml",
        help="Read Graphviz -Tjson from stdin and write clean layout JSON.",
    )
    parser.add_argument(
        "--bands",
        type=Path,
        metavar="COURSES.toml",
        help="Read Graphviz -Tjson from stdin and write term bands for _background.",
    )
    parser.add_argument(
        "--check",
        type=Path,
        metavar="COURSES.toml",
        help="Read Graphviz -Tjson from stdin and fail if it breaks a layout limit.",
    )
    parser.add_argument(
        "--layout",
        type=Path,
        metavar="LAYOUT.toml",
        help="Presentation settings: group colors, course order, and limits.",
    )
    parser.add_argument("courses", nargs="?", type=Path, help="Path to COURSES.toml")
    return parser


def render_chart(
    chart: Chart,
    graph_name: str,
    args: argparse.Namespace,
    *,
    chain_courses: bool = True,
) -> str:
    """Render a chart as DOT with parsed command-line options."""
    return render_dot(
        graph_name,
        chart,
        resolve_edges(chart.terms),
        char_aspect=args.char_aspect,
        cell_padding=args.cell_padding,
        max_title_width=args.max_title_width,
        ranksep=args.ranksep,
        nodesep=args.nodesep,
        include_legend=not args.no_legend,
        compact=args.compact,
        chain_courses=chain_courses,
    )


def load_inputs(
    courses: Path, layout: Path | None
) -> tuple[Chart, Presentation]:
    """Load a chart and its layout, exiting with the faulty file's name."""
    path = courses
    try:
        chart = load_chart(courses)
        resolve_edges(chart.terms)
        if layout is None:
            return chart, Presentation()
        path = layout
        presentation = load_presentation(layout)
        return apply_presentation(chart, presentation), presentation
    except (DataError, tomllib.TOMLDecodeError) as error:
        sys.exit(f"{path}: {error}")
    except OSError as error:
        sys.exit(f"{path}: {error.strerror}")


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.style_svg:
        dark_fills = {}
        if args.courses is not None:
            chart, _ = load_inputs(args.courses, args.layout)
            dark_fills = {g.color: g.dark_color for g in chart.groups if g.dark_color}
        try:
            sys.stdout.write(style_svg(sys.stdin.read(), dark_fills))
        except ValueError as error:
            sys.exit(f"--style-svg: {error}")
        return

    courses = args.check or args.bands or args.to_json or args.courses
    if courses is None:
        parser.error("COURSES.toml is required")
    chart, presentation = load_inputs(courses, args.layout)
    chart_name = courses.stem.removeprefix("courses_")

    if args.check is not None:
        quality = measure(chart, json.load(sys.stdin))
        print(f"{chart_name}: {quality}")
        problems = quality.violations(presentation.limits)
        if problems:
            sys.exit(
                f"{chart_name}: {'; '.join(problems)}\n"
                f"Run 'make tune NAME={courses.stem}' to look for a better course"
                f" order, or adjust the limits in {args.layout}."
            )
        return

    if args.bands is not None:
        print(term_bands(chart, json.load(sys.stdin)))
        return

    if args.to_json is not None:
        payload = build_layout_json(
            chart_name,
            chart,
            json.load(sys.stdin),
            char_aspect=args.char_aspect,
            cell_padding=args.cell_padding,
            max_title_width=args.max_title_width,
            compact=args.compact,
        )
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return

    sys.stdout.write(render_chart(chart, chart_name, args))
