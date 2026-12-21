"""Search for a more readable course order and save it to the layout file.

Usage: python3 -m flowchart.tune COURSES.toml LAYOUT.toml \\
           --variant FONT "FLOWCHART ARGS" [--variant ...]

Each variant is one rendering of the chart; orders are scored on all of them.
Orders that break fewer layout limits always win; the score decides ties.
"""

import argparse
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import partial
import json
import math
import os
from pathlib import Path
import random
import shlex
import subprocess
import sys
import time
import tomllib

from .cli import build_parser, load_inputs, render_chart
from .models import Chart, DataError
from .presentation import load_presentation, replace_order
from .quality import Quality, measure

Order = dict[str, tuple[str, ...]]

DOT_TIMEOUT = 60
SURVIVORS = 4


@dataclass(frozen=True)
class Variant:
    font: str
    args: argparse.Namespace


@dataclass(frozen=True)
class Candidate:
    order: Order
    qualities: tuple[Quality, ...] = ()
    problems: tuple[str, ...] = ()

    @property
    def score(self) -> float:
        if not self.qualities:
            return math.inf
        return sum(quality.score for quality in self.qualities)

    @property
    def rank(self) -> tuple[float, float]:
        """Sort key: broken limits first, then score; failed layouts go last."""
        return (len(self.problems) if self.qualities else math.inf, self.score)


def order_of(chart: Chart) -> Order:
    return {
        term.name: tuple(course.node_id for course in term.courses)
        for term in chart.terms
    }


def reorder(chart: Chart, order: Order) -> Chart:
    terms = []
    for term in chart.terms:
        rank = order[term.name].index
        courses = sorted(term.courses, key=lambda course: rank(course.node_id))
        terms.append(replace(term, courses=tuple(courses)))
    return replace(chart, terms=tuple(terms))


def run_dot(source: str, font: str) -> dict | None:
    fonts = [f"-{kind}fontname={font}" for kind in "GNE"]
    try:
        result = subprocess.run(
            ["dot", "-Tjson", *fonts],
            input=source,
            capture_output=True,
            text=True,
            timeout=DOT_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return None
    return json.loads(result.stdout) if result.returncode == 0 else None


def evaluate(
    chart: Chart,
    variants: Sequence[Variant],
    limits: Mapping[str, float],
    order: Order,
) -> Candidate:
    """Lay out one order in every variant; a failed layout scores infinity."""
    ordered = reorder(chart, order)
    qualities = []
    for variant in variants:
        geometry = run_dot(render_chart(ordered, "tune", variant.args), variant.font)
        if geometry is None:
            return Candidate(order)
        qualities.append(measure(ordered, geometry))
    problems = [
        f"{variant.font}: {problem}"
        for variant, quality in zip(variants, qualities)
        for problem in quality.violations(limits)
    ]
    return Candidate(order, tuple(qualities), tuple(problems))


def propose(chart: Chart, variant: Variant, seed: int) -> Order:
    """Let Graphviz order the courses itself, from a shuffled starting point."""
    rng = random.Random(seed)
    order = {
        name: tuple(rng.sample(node_ids, len(node_ids)))
        for name, node_ids in order_of(chart).items()
    }
    shuffled = reorder(chart, order)
    source = render_chart(shuffled, "tune", variant.args, chain_courses=False)
    geometry = run_dot(source, variant.font)
    if geometry is None:
        return order
    height = {
        obj["name"]: float(obj["pos"].split(",")[1])
        for obj in geometry["objects"]
        if "pos" in obj
    }
    return {
        name: tuple(sorted(node_ids, key=lambda node_id: -height[node_id]))
        for name, node_ids in order.items()
    }


def mutate(order: Order, rng: random.Random) -> Order:
    """Move one or two courses to another place in their term."""
    result = dict(order)
    movable = [name for name, node_ids in order.items() if len(node_ids) > 1]
    for _ in range(rng.choice((1, 1, 2)) if movable else 0):
        name = rng.choice(movable)
        node_ids = list(result[name])
        moved = node_ids.pop(rng.randrange(len(node_ids)))
        node_ids.insert(rng.randrange(len(node_ids) + 1), moved)
        result[name] = tuple(node_ids)
    return result


def select(candidates: Sequence[Candidate]) -> list[Candidate]:
    """Keep the best few distinct orders, preferring earlier ones on ties."""
    kept: list[Candidate] = []
    for candidate in sorted(candidates, key=lambda c: c.rank):
        if all(candidate.order != other.order for other in kept):
            kept.append(candidate)
    return kept[:SURVIVORS]


def search(
    chart: Chart,
    variants: Sequence[Variant],
    limits: Mapping[str, float],
    *,
    seconds: float,
    seed: int,
    jobs: int,
) -> tuple[Candidate, Candidate]:
    """Return the current and best orders: half fresh starts, half refinement."""
    rng = random.Random(seed)
    start = time.monotonic()
    batch = 2 * jobs
    with ProcessPoolExecutor(jobs) as pool:
        score = partial(evaluate, chart, variants, limits)
        current = pool.submit(score, order_of(chart)).result()
        if not current.qualities:
            raise RuntimeError("dot could not lay out the current chart")
        best = [current]
        while time.monotonic() - start < seconds / 2:
            seeds = [rng.getrandbits(32) for _ in range(batch)]
            orders = pool.map(partial(propose, chart, variants[0]), seeds)
            best = select([*best, *pool.map(score, list(orders))])
        while time.monotonic() - start < seconds:
            orders = [mutate(best[i % len(best)].order, rng) for i in range(batch)]
            best = select([*best, *pool.map(score, orders)])
    return current, best[0]


def save_order(path: Path, order: Order, original: Mapping[str, Sequence[str]]) -> None:
    """Write an order, keeping other edits made to the file since it was read."""
    if load_presentation(path).order != original:
        raise DataError(
            "[order] was edited during the search, so it was left alone;"
            " the order found is above"
        )
    text = path.read_text(encoding="utf-8")
    path.write_text(replace_order(text, order), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="flowchart.tune", description=__doc__)
    parser.add_argument("courses", type=Path)
    parser.add_argument("layout", type=Path)
    parser.add_argument(
        "--variant", nargs=2, action="append", required=True, metavar=("FONT", "ARGS")
    )
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    args = parser.parse_args(argv)

    variants = [
        Variant(font, build_parser().parse_args(shlex.split(flags)))
        for font, flags in args.variant
    ]
    chart, presentation = load_inputs(args.courses, args.layout)
    try:
        # Reject an unwritable layout before searching.
        replace_order(args.layout.read_text(encoding="utf-8"), {})
        current, best = search(
            chart,
            variants,
            presentation.limits,
            seconds=args.seconds,
            seed=args.seed,
            jobs=args.jobs,
        )
    except (DataError, RuntimeError) as error:
        sys.exit(f"{args.layout}: {error}")

    for label, candidate in (("current", current), ("best", best)):
        print(f"{label}: score {candidate.score:.1f}")
        for quality in candidate.qualities:
            print(f"    {quality}")
    if best.problems:
        print("The best order still breaks limits:")
        for problem in best.problems:
            print(f"    {problem}")
    if best.rank >= current.rank:
        print("No better order found; layout file unchanged.")
        return
    try:
        save_order(args.layout, best.order, presentation.order)
    except (DataError, tomllib.TOMLDecodeError, OSError) as error:
        print(replace_order("[order]\n", best.order), end="")
        sys.exit(f"{args.layout}: {error}")
    print(f"Wrote {args.layout}")


if __name__ == "__main__":
    main()
