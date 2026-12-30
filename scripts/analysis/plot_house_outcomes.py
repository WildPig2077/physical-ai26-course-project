"""Render side-start outcomes from the checked-in episode tables, with no simulator."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parents[2] / "docs/advanced-level/evidence"
DEV_SEEDS = (9318, 9321, 9322, 9323)
TEST_SEEDS = (9324, 9325)
ARMS = ("A", "B", "G2", "G4")
PAIRED = ("A", "G4")
X = "#b24436"
GREEN = "#167769"
GOLD = "#d89b31"
BOUNDARY = "#d7e1e5"


def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def outcomes(root, demos):
    groups = defaultdict(dict)

    def add(row, arm, seeds, prefix=""):
        s, k = map(int, row["case"].split("-"))
        key = s, arm
        if s not in seeds or arm not in (ARMS if seeds == DEV_SEEDS else PAIRED) or k in groups[key]:
            raise ValueError(f"Unexpected or duplicate row {key}, {k}")
        ok, placed, slow = (int(row[prefix+flag]) for flag in ("stacked", "placed", "speed_only"))
        if (ok, placed, slow) not in ((1, 1, 0), (0, 1, 1), (0, 0, 0)):
            raise ValueError(f"Inconsistent verdicts at {key}, {k}")
        groups[key][k] = (ok, placed, int(row[prefix+"table_ticks"]) > 0, row["family_seed"])

    for row in read_table(root/f"advanced{demos}-cases.csv"):
        add(row, row["arm"], DEV_SEEDS)
    if demos == 55:
        for row in read_table(root/"transfer55-a-g4-9324-9325.csv"):
            for arm, label in zip(PAIRED, ("control_", "candidate_")):
                add(row, arm, TEST_SEEDS, label)
    for seed in DEV_SEEDS + (TEST_SEEDS if demos == 55 else ()):
        for arm in ARMS if seed in DEV_SEEDS else PAIRED:
            data = groups[seed, arm]
            if sorted(data) != list(range(56, 80)):
                raise ValueError(f"Missing or unexpected cases for {seed} {arm}")
            for k, (_, _, _, family) in data.items():
                if family != groups[seed, "A"][k//2*2][3]:
                    raise ValueError(f"Family mismatch at {seed}-{k} {arm}")
    return groups


def render(groups, demos):
    height = 858 if demos == 55 else 668
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 {height}" width="1120" height="{height}">',
                f'<title>Side starts with the {demos}-demonstration model</title>',
                '<rect width="100%" height="100%" fill="#fbfcfd"/>']
    put = elements.append

    def text(x, y, words, size=15, color="#183447", weight=500, anchor="start"):
        put(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" '
            f'font-family="Arial, Helvetica, sans-serif" fill="{color}">{words}</text>')

    def mark(x, y, ok, placed, contact=False):
        if ok:
            put(f'<circle cx="{x}" cy="{y}" r="7" fill="{GREEN}"/>')
        elif placed:
            put(f'<path d="M{x} {y-9}l9 9 -9 9 -9 -9Z" fill="{GOLD}"/>')
        else:
            put(f'<path d="M{x-6} {y-6}l12 12m-12 0l12 -12" fill="none" stroke="{X}" stroke-width="3.5"/>')
        if contact:
            put(f'<circle cx="{x}" cy="{y}" r="11" fill="none" stroke="#222c37" stroke-width="2"/>')

    def section(y, title, seeds, arms):
        text(28, y, title, 18, GREEN, 700)
        text(28, y+28, "Seed", 14)
        text(101, y+28, "Version", 14)
        text(942, y+28, "Passed", 14, anchor="middle")
        text(1040, y+28, "Placed", 14, anchor="middle")
        y += 48
        for seed in seeds:
            text(28, y + 5, str(seed), 16, weight=700)
            for i in range(12):
                x = 176 + 61 * i
                if i % 2 == 0:
                    put(f'<rect x="{x-15}" y="{y-13}" width="61" height="{26*len(arms)}" fill="#e9eff2"/>')
            put(f'<path d="M28 {y-13}H1090" stroke="{BOUNDARY}"/>')
            for arm in arms:
                data = groups[seed, arm]
                text(101, y+5, arm, weight=700)
                for i in range(24):
                    ok, placed, contact, _ = data[i+56]
                    mark(176 + 61 * (i//2) + 29 * (i%2), y, ok, placed, contact)
                for x, v in ((942, 0), (1040, 1)):
                    text(x, y+5, f"{sum(r[v] for r in data.values())}/24", weight=700, anchor="middle")
                y += 26
            y += 6
        top = y - len(seeds) * (26 * len(arms) + 6) - 20
        for i in range(24):
            text(176+61*(i//2)+29*(i%2), top, str(i+56), 14, anchor="middle")

    text(28, 40, f"Side starts   /   {demos} demonstrations", 27, weight=700)
    text(28, 68, "Each pair of columns shares one layout with two fall directions. Counts on the right are out of 24 trials per row.", 16)
    for x, caption, values in [(36, "Passed original rule", (1, 1)), (285, "Placed, speed limit failed", (0, 1)),
                               (531, "Not placed", (0, 0)), (744, "Ring = arm contacted table", (1, 1, True))]:
        mark(x, 102, *values)
        text(x+19, 107, caption, 16)
    section(148, "Development layouts", DEV_SEEDS, ARMS)
    if demos == 55:
        section(661, "New layouts fixed before evaluation", TEST_SEEDS, PAIRED)
    text(28, height-21, "A = reference   |   B = wider search, optional 4 mm drop   |   G2 = revised grasp and push   |   G4 = G2 with optional pad shift", 15)
    put("</svg>")
    return "\n".join(elements) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demos", type=int, choices=(7, 55), required=True)
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(render(outcomes(args.evidence, args.demos), args.demos), encoding="utf-8", newline="\n")
