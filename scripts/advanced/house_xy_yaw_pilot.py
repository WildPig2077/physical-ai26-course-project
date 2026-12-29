"""Build a geometry-only XY/yaw development pilot. No simulator or dataset access.

These are candidate *geometric centers*, not USD root poses. A 90 mm separation
test does not establish reachability, camera visibility or gripper clearance.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path


def relative_yaw(red: float, green: float) -> float:
    """Shortest signed turn from roof to bridge for a 180-degree symmetry."""
    return (green - red + 90) % 180 - 90


def _variant(name: str, red: float, green: float) -> dict:
    turn = round(relative_yaw(red, green), 6)
    return dict(variant=name, red_yaw_deg=red, green_yaw_deg=green,
                signed_turn_deg=turn, shortest_turn_deg=abs(turn))


def generate(seed: int = 9317) -> dict:
    """Two joint-rotation cases per 15-degree magnitude bin, one in each direction."""
    master = random.Random(seed)
    strata = [(i, sign) for i in range(6) for sign in (-1, 1)]
    master.shuffle(strata)
    families = []
    draws = 0
    for i, (family_seed, (band, sign)) in enumerate(zip(master.sample(range(2**31), 12), strata)):
        rng = random.Random(family_seed)
        while True:
            draws += 1
            red, green = [(round(rng.uniform(3.22, 3.50), 6), round(rng.uniform(.78, .94), 6))
                          for _ in range(2)]
            if math.dist(red, green) >= .090:
                break
        # Draw inside the stratum to avoid ambiguous signed bins at exact boundaries.
        r = round(rng.random() * 180, 6) % 180
        magnitude = 15 * band + rng.randrange(1, 15_000_000) / 1_000_000
        g = round((r + sign * magnitude) % 180, 6) % 180
        families.append(dict(
            family_id=f"xy_yaw_pilot_{i:02d}", family_seed=family_seed,
            red_center_xy_m=list(red), green_center_xy_m=list(green),
            variants=[_variant("A", 0, 0), _variant("B", r, 0),
                      _variant("C", 0, g), _variant("D", r, g)],
        ))
    return dict(scope="geometry_only_not_a_rollout_or_frozen_split", seed=seed,
                xy_draws=draws, min_center_distance_m=.090, families=families)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=9317)
    parser.add_argument("--out", type=Path, help="New JSON file. Default: print to stdout.")
    args = parser.parse_args()
    text = json.dumps(generate(args.seed), indent=2, allow_nan=False)
    if args.out is None:
        print(text)
    else:
        with args.out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text + "\n")


if __name__ == "__main__":
    main()
