#!/usr/bin/env python3
"""Generate a Graphviz course flowchart from TOML course data.

Usage: flowchart.py COURSES.toml > COURSES.gv

Terms are listed in order, each with the courses taken that term:

    [[term]]
    name = "Fall 2022"

    [[term.course]]
    code = "ECHM 411R"
    title = "Chemical Engineering Design 1"
    instructors = [{ given = "Ryan", family = "Anderson" }]
    credits = 3
    prereqs = ["ECHM 321", "ECHM 322", "ECHM 323", "ECHM 328"]
    coreqs = ["EGEN 310R"]
    exceptions = ["ECHM 328"]

Instructors render as given initial and family name ("R. Anderson"); an
empty list renders as "N/A". Prereqs are drawn solid and must come from an
earlier term, unless listed in exceptions. Coreqs are drawn dashed and may
come from the same or an earlier term. Term credit totals are computed.
"""

import html
import sys
import tomllib
from pathlib import Path


class DataError(Exception):
    pass


def quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def instructors(c):
    names = [f"{i['given'][0]}. {i['family']}" for i in c.get("instructors", [])]
    return "/".join(names) or "N/A"


def course_label(c):
    cells = [c["code"], instructors(c), str(c["credits"])]
    cells = "".join(f"<TD>{html.escape(x)}</TD>" for x in cells)
    title = html.escape(c["title"])
    return (
        '<<TABLE BORDER="3" CELLBORDER="2" CELLSPACING="0" CELLPADDING="4">'
        f'<TR>{cells}</TR><TR><TD COLSPAN="3">{title}</TD></TR></TABLE>>'
    )


def load(path):
    with open(path, "rb") as f:
        data = tomllib.load(f)

    terms = data.get("term", [])
    by_code = {}
    for index, term in enumerate(terms):
        term["courses"] = term.pop("course", [])
        for c in term["courses"]:
            c["term"] = index
            c.setdefault("prereqs", [])
            c.setdefault("coreqs", [])
            c.setdefault("exceptions", [])
            by_code.setdefault(c["code"], []).append(c)

    # Node IDs are course codes, suffixed when a course appears more than once.
    for code, cs in by_code.items():
        for n, c in enumerate(cs, 1):
            c["id"] = code if len(cs) == 1 else f"{code}-{n}"

    def resolve(c, code, kind):
        cs = by_code.get(code)
        if not cs:
            raise DataError(f"{c['code']}: unknown {kind} {code}")
        if len(cs) > 1:
            raise DataError(f"{c['code']}: {kind} {code} is ambiguous")
        return cs[0]

    for term in terms:
        for c in term["courses"]:
            for code in c["exceptions"]:
                if code not in c["prereqs"]:
                    raise DataError(f"{c['code']}: exception {code} is not a prereq")
            for code in c["prereqs"]:
                p = resolve(c, code, "prereq")
                if p["term"] >= c["term"] and code not in c["exceptions"]:
                    raise DataError(
                        f"{c['code']}: prereq {code} is not from an earlier term"
                    )
            for code in c["coreqs"]:
                p = resolve(c, code, "coreq")
                if p["term"] > c["term"]:
                    raise DataError(f"{c['code']}: coreq {code} is from a later term")

    return terms, by_code


def generate(name, terms, by_code):
    out = [f"digraph {quote(name)} {{"]
    out.append("    ranksep=.75; rankdir=LR; concentrate=true; splines=ortho;")
    out.append("")

    out.append("    {node [shape=plaintext,fontsize=16];")
    out.append("        " + " -> ".join(quote(t["name"]) for t in terms) + ";")
    out.append("    }")
    for t in terms:
        credits = sum(c["credits"] for c in t["courses"])
        out.append(f'    {quote(t["name"])} [label="\\N\\n{credits} credits"];')
    out.append("")

    out.append("    {node [shape=none,margin=0];")
    for t in terms:
        ids = "".join(f" {quote(c['id'])};" for c in t["courses"])
        out.append(f"        {{rank=same; {quote(t['name'])};{ids}}}")
    out.append("    }")
    out.append("")

    for t in terms:
        out.append(f"    // {t['name']}")
        for c in t["courses"]:
            out.append(f"    {quote(c['id'])} [label={course_label(c)}];")
        out.append("")

    out.append("    // Prerequisites (solid) and corequisites (dashed)")
    for t in terms:
        for c in t["courses"]:
            for code in c["prereqs"]:
                out.append(f"    {quote(by_code[code][0]['id'])} -> {quote(c['id'])};")
            for code in c["coreqs"]:
                out.append(
                    f"    {quote(by_code[code][0]['id'])} -> {quote(c['id'])}"
                    " [style=dashed];"
                )
    out.append("}")
    return "\n".join(out) + "\n"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.strip())
    path = Path(sys.argv[1])
    try:
        terms, by_code = load(path)
    except DataError as e:
        sys.exit(f"{path}: {e}")
    name = path.stem.removeprefix("courses_")
    sys.stdout.write(generate(name, terms, by_code))


if __name__ == "__main__":
    main()
