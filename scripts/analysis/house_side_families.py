"""Recount paired end-face placements using the public CSVs and standard Python.

No Isaac Sim, traces or checkpoint needed. These are counts of archived
classifications. Only the trajectory audit can establish that labels are true.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from scripts.advanced.house_xy_yaw_pilot import generate

SEEDS = (9318, 9321, 9322, 9323)
EVIDENCE = Path(__file__).resolve().parents[2] / "docs/advanced-level/evidence"
ARMS = ("before", "after")
METRICS = ("placed", "stacked")
DIRECTIONS = ("minus90", "plus90")


def bit(row, name):
    value = row.get(name)
    if value not in ("0", "1"):
        raise ValueError(f"Missing or non-binary {name}")
    return int(value)


def pair_rows(seed, rows):
    """Match the side_sweep order in house_xy_yaw_reset.cases."""
    if len(rows) != 24:
        raise ValueError(f"Expected one full 24-case batch for {seed}")
    for j, family in enumerate(generate(seed)["families"]):
        i = 56 + 2*j
        pose = next(v for v in family["variants"] if v["variant"] == "D")
        result = dict(
            pilot_seed=seed, family_seed=family["family_seed"],
            red_target_x_m=family["red_center_xy_m"][0], red_target_y_m=family["red_center_xy_m"][1],
            green_target_x_m=family["green_center_xy_m"][0], green_target_y_m=family["green_center_xy_m"][1],
            red_yaw_deg=pose["red_yaw_deg"], green_yaw_deg=pose["green_yaw_deg"],
            signed_turn_deg=pose["signed_turn_deg"],
        )
        for k, direction in enumerate(DIRECTIONS):
            row = rows[2*j+k]
            if (row["pilot_seed"], row["family_seed"], row["index"]) != (
                    str(seed), str(family["family_seed"]), str(i+k)):
                raise ValueError(f"Wrong family or case order at {seed}/{i+k}")
            result[direction+"_index"] = i+k
            for side in ARMS:
                placed = bit(row, side+"_placed")
                scored = bit(row, side+"_stacked")
                for field in ("geometry_30", "arm_clear_30", "supported_30"):
                    if placed and not bit(row, side+"_"+field):
                        raise ValueError(f"Placement conflicts with {field} at {seed}/{i+k}")
                if bit(row, side+"_speed_only") != int(placed and not scored):
                    raise ValueError(f"Contradictory speed flag at {seed}/{i+k}")
                result[f"{side}_placed_{direction}"] = placed
                result[f"{side}_stacked_{direction}"] = scored
        for arm in ARMS:
            for metric in METRICS:
                keys = [f"{arm}_{metric}_{direction}" for direction in DIRECTIONS]
                result[f"{arm}_{metric}_both"] = min(result[key] for key in keys)
        yield result


def count(families, metric, suffix):
    paired = [tuple(row[f"{arm}_{metric}_{suffix}"] for arm in ARMS) for row in families]
    return dict(before=sum(a for a, _ in paired), after=sum(b for _, b in paired),
                gained=paired.count((0, 1)), lost=paired.count((1, 0)), n=len(paired))


def collect(directory=EVIDENCE):
    rows = []
    for seed in SEEDS:
        with (directory / f"recovery-{seed}.csv").open(encoding="utf-8", newline="") as stream:
            rows.extend(pair_rows(seed, list(csv.DictReader(stream))))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Optional new per-family CSV")
    args = parser.parse_args()
    rows = collect()
    for metric in METRICS:
        for suffix in (*DIRECTIONS, "both"):
            print(metric, suffix, count(rows, metric, suffix))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
