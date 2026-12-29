"""Choose first unseen D families using geometry only. No model or outcome fields."""
import argparse
import csv
import hashlib
import io
from itertools import product
from pathlib import Path

from scripts.diagnostics import house_xy_yaw_reset as reset
from scripts.diagnostics import house_yaw_coverage as cov


DEFAULT = Path("docs/advanced-level/evidence/xy-yaw-d-coverage.csv")
INDICES = tuple(range(3, 48, 4))


def missing(path):
    occupied, designs = set(), set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["source"] != "D_rgb":
                continue
            design = (int(r["seed"]), int(r["index"]))
            cov.check(design not in designs, "duplicate original design")
            designs.add(design)
            features = cov.features(*(float(r[k]) for k in cov.POSE))
            cell = (int(r["rel_xy"]), int(r["turn_bin"]))
            cov.check(cell == (features["rel_xy"], features["turn_bin"]), "original cell")
            occupied.add(cell)
    cov.check(designs == cov.D_IDS, "incomplete D coverage")
    gaps = set(product(range(8), range(6))) - occupied
    cov.check(len(gaps) == 21, "expected 21 unoccupied cells")
    return gaps


def select(path=DEFAULT):
    gaps = missing(path)
    used = {list(reset.cases(s))[i][0]["family_seed"] for s, i in cov.D_IDS}
    rows = []
    for seed in range(9401, 10401):
        cases = list(reset.cases(seed))
        for i in INDICES:
            family, variant, red, green, roll = cases[i]
            cov.check(variant == "D" and roll == 0, "unexpected geometry")
            pose = (*family["red_center_xy_m"], *family["green_center_xy_m"], red, green)
            x = cov.features(*pose)
            cell = (x["rel_xy"], x["turn_bin"])
            key = family["family_seed"]
            if key in used or cell not in gaps:
                continue
            rows.append(dict(seed=seed, index=i, family_seed=key, rel_xy=cell[0], turn_bin=cell[1],
                             **dict(zip(cov.POSE, pose))))
            used.add(key)
            gaps.remove(cell)
            if not gaps:
                return rows
    raise ValueError(f"unfilled cells after 1000 seeds: {sorted(gaps)}")


def encode(rows):
    f = io.StringIO()
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue().encode("utf8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--coverage", type=Path, default=DEFAULT)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    rows = select(args.coverage)
    raw = encode(rows)
    with args.out.open("xb") as out:
        out.write(raw)
    print(len(rows), rows[0]["seed"], rows[-1]["seed"], hashlib.sha256(raw).hexdigest())
    print([(r["seed"], r["index"], r["rel_xy"], r["turn_bin"]) for r in rows])


if __name__ == "__main__":
    main()
