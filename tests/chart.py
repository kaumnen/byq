#!/usr/bin/env python3
"""Draw docs/speed-*.svg from the table that bench.py prints and the readme has: chart.py"""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# text, quiet text, uq, the others
THEMES = {"light": ("#1f2328", "#59636e", "#257de0", "#c8ccd1"), "dark": ("#f0f6fc", "#9198a1", "#338ced", "#4b535d")}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
LEFT, COLUMN, ROW, BAR, TOP = 92, 212, 30, 20, 34
LONGEST, WIDTH = 1.1, 144  # seconds and pixels, longer bars get cut


def seconds(cell):
    number, unit = cell.strip("* ").split()
    return float(number) / (1000 if unit == "ms" else 1)


def table():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        rows = [[c.strip() for c in line.strip("|\n").split("|")] for line in f if re.search(r"read a value|\d m?s\b.*\|$", line)]
    names = [re.sub(r"\*|\[(.*?)\]\(.*?\) [\d.]+", r"\1", r[0]) for r in rows[1:]]
    return rows[0][1:], [(name, [c.strip("*") for c in r[1:]]) for name, r in zip(names, rows[1:])]


def bar(x, y, took, fill):
    if took <= LONGEST:
        w = took / LONGEST * WIDTH - 4
        return f'<path d="M{x} {y}h{w:.1f}a4 4 0 0 1 4 4v{BAR - 8}a4 4 0 0 1 -4 4h-{w:.1f}z" fill="{fill}"/>'
    w = WIDTH - 24
    return (f'<path d="M{x} {y}h{w + 6}l-6 {BAR}h-{w}z" fill="{fill}"/>'
            f'<path d="M{x + w + 11} {y}h9a4 4 0 0 1 4 4v{BAR - 8}a4 4 0 0 1 -4 4h-15z" fill="{fill}"/>')


def draw(theme):
    ink, quiet, ours, others = THEMES[theme]
    tasks, rows = table()
    width, height = LEFT + COLUMN * len(tasks), TOP + ROW * len(rows) - (ROW - BAR)
    said = "; ".join(f"{task}: " + ", ".join(f"{name} {cells[i]}" for name, cells in rows) for i, task in enumerate(tasks))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
           f'font-family="{FONT}" font-size="14">', f"<title>Time for 11 MB of yaml. {said}</title>"]
    out += [f'<text x="{LEFT + COLUMN * i}" y="16" fill="{quiet}">{task}</text>' for i, task in enumerate(tasks)]
    for r, (name, cells) in enumerate(rows):
        y, bold = TOP + ROW * r, ' font-weight="600"' if name == "uq" else ""
        out.append(f'<text x="{LEFT - 12}" y="{y + 15}" text-anchor="end" fill="{ink}"{bold}>{name}</text>')
        for i, cell in enumerate(cells):
            x, took = LEFT + COLUMN * i, seconds(cell)
            out.append(bar(x, y, took, ours if bold else others))
            end = x + min(took / LONGEST, 1) * WIDTH + 8
            out.append(f'<text x="{end:.1f}" y="{y + 15}" fill="{ink if bold else quiet}"{bold}>{cell}</text>')
    with open(os.path.join(ROOT, "docs", f"speed-{theme}.svg"), "w", encoding="utf-8") as f:
        f.write("\n".join([*out, "</svg>", ""]))
    return said


said = [draw(theme) for theme in THEMES][0]
print(said)
