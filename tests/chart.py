#!/usr/bin/env python3
"""Draw docs/speed-*.svg from the table that bench.py prints and the readme has: chart.py"""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# text, quiet text, uq, the others
THEMES = {"light": ("#1f2328", "#59636e", "#257de0", "#c8ccd1"), "dark": ("#f0f6fc", "#9198a1", "#338ced", "#4b535d")}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
NAME, COLUMN, ROW, BAR, TOP = 52, 240, 30, 20, 34
WIDTH = 106  # of the longest bar


def seconds(cell):
    number, unit = cell.strip("* ").split()
    return float(number) / (1000 if unit == "ms" else 1)


def table():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        rows = [[c.strip() for c in line.strip("|\n").split("|")] for line in f if re.search(r"read a value|\d m?s\b.*\|$", line)]
    names = [re.sub(r"\*|\[(.*?)\]\(.*?\) [\d.]+", r"\1", r[0]) for r in rows[1:]]
    return rows[0][1:], [(name, [c.strip("*") for c in r[1:]]) for name, r in zip(names, rows[1:])]


def draw(theme):
    ink, quiet, ours, others = THEMES[theme]
    tasks, rows = table()
    longest = max(seconds(c) for _, cells in rows for c in cells)
    width, height = COLUMN * len(tasks), TOP + ROW * len(rows) - (ROW - BAR)
    out, said = [], []
    for i, task in enumerate(tasks):
        x = COLUMN * i + NAME
        out.append(f'<text x="{x}" y="16" fill="{quiet}">{task}</text>')
        fastest = sorted(((name, cells[i]) for name, cells in rows), key=lambda r: seconds(r[1]))
        said.append(f"{task}: " + ", ".join(f"{name} {cell}" for name, cell in fastest))
        for r, (name, cell) in enumerate(fastest):
            y, w, uq = TOP + ROW * r, seconds(cell) / longest * WIDTH, name == "uq"
            bold = ' font-weight="600"' if uq else ""
            out.append(f'<text x="{x - 10}" y="{y + 15}" text-anchor="end" fill="{ink}"{bold}>{name}</text>')
            out.append(f'<path d="M{x} {y}h{w - 4:.1f}a4 4 0 0 1 4 4v{BAR - 8}a4 4 0 0 1 -4 4h-{w - 4:.1f}z" fill="{ours if uq else others}"/>')
            out.append(f'<text x="{x + w + 8:.1f}" y="{y + 15}" fill="{ink if uq else quiet}"{bold}>{cell}</text>')
    said = "; ".join(said)
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
            f'font-family="{FONT}" font-size="14">')
    with open(os.path.join(ROOT, "docs", f"speed-{theme}.svg"), "w", encoding="utf-8") as f:
        f.write("\n".join([head, f"<title>Time for 11 MB of yaml. {said}</title>", *out, "</svg>", ""]))
    return said


print([draw(theme) for theme in THEMES][0])
