"""Coverage of post-warmup object centres. CPU only. No change to task scoring.

Use --csv for the standalone public table. To rebuild from archives use
--dataset, --replay-report, --batches, --evidence and --out together.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from bisect import bisect_right
from decimal import Decimal
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

ABS = ((3.22, 3.29, 3.36, 3.43, 3.50), (.78, .86, .94))
REL = ((-.28, -.14, 0., .14, .28), (-.16, 0., .16))
POSE = ("red_x_m", "red_y_m", "green_x_m", "green_y_m", "red_deg", "green_deg")
D_IDS = {(s, i) for s in range(9317, 9321) for i in range(3, 48, 4)}
REPORT = "e038d86dbca809282f4c5a91c71c22cdf8910696cc0e5f77073263693233aa73"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def cell(x, y, edges):
    """Y-major, 0..7. Include the exact upper endpoint; never clip outliers."""
    if not all(e[0] <= v <= e[-1] for v, e in zip((x, y), edges)):
        return -1
    ix, iy = (bisect_right(e[1:-1], v) for v, e in zip((x, y), edges))
    return ix + 4*iy


def features(rx, ry, gx, gy, red, green):
    check(all(map(math.isfinite, (rx, ry, gx, gy, red, green))), "invalid pose")
    # Subtract the decimal coordinates printed in the evidence table. For
    # example, 3.36 - 3.22 in binary falls just below the 0.14 m boundary.
    dx, dy = (float(Decimal(str(r))-Decimal(str(g))) for r, g in ((rx, gx), (ry, gy)))
    # Floating point modulo may round a tiny negative input to exactly 180.
    red, green = ((v % 180.) % 180. for v in (red, green))
    turn = math.remainder(green-red, 180.)
    if turn == 90.:
        turn = -90.
    return dict(dx_m=dx, dy_m=dy, turn_deg=turn, side="left" if dx < 0 else "right" if dx > 0 else "equal",
                red_xy=cell(rx, ry, ABS), green_xy=cell(gx, gy, ABS), rel_xy=cell(dx, dy, REL),
                red_bin=int(red//30), green_bin=int(green//30), turn_bin=bisect_right(range(-60, 90, 30), turn))

def row(source, seed, index, pose, replay="", gt="", rgb="", contour=""):
    return dict(source=source, seed=seed, index=index, **dict(zip(POSE, pose)), **features(*pose),
                replay_success=replay, gt_success=gt, rgb_success=rgb, contour_success=contour)


def summary(rows):
    """Validate identities and recompute all bins and all denominators from the public CSV."""
    train, dev = [], []
    for raw in rows:
        replay = raw["source"] == "train_replay"
        check(replay or raw["source"] == "D_rgb", "unknown source")
        seed = raw["seed"]
        check((not replay or seed == "") and (replay or seed != ""), "seed")
        pose = [float(raw[k]) for k in POSE]
        check(all(0 <= yaw < 180 for yaw in pose[-2:]), "noncanonical yaw")
        r = row(raw["source"], "" if replay else int(seed), int(raw["index"]), pose)
        for k, v in features(*pose).items():
            check(str(raw[k]) == str(v), "inconsistent "+k)
        for key in ("replay_success", "gt_success", "rgb_success", "contour_success"):
            if replay == (key == "replay_success"):
                check(str(raw[key]) in ("0", "1"), "missing outcome")
                r[key] = int(raw[key])
            else:
                check(raw[key] == "", "mixed denominators")
        (train if replay else dev).append(r)
    check(sorted(r["index"] for r in train) == list(range(55)), "incomplete demonstration IDs")
    check(len(dev) == 48 and {(r["seed"], r["index"]) for r in dev} == D_IDS, "missing or duplicate D IDs")

    def occupied(group, *keys):
        values = {tuple(r[k] for k in keys) for r in group}
        return sum(-1 not in v for v in values)

    def position(group):
        return {k: [occupied(group, k), sum(r[k] == -1 for r in group)]
                for k in ("red_xy", "green_xy", "rel_xy")}

    by_side = {}
    for side in ("left", "right", "equal"):
        group = [r for r in dev if r["side"] == side]
        by_side[side] = dict(n=len(group), **{key: sum(r[key+"_success"] for r in group)
                                              for key in ("gt", "rgb", "contour")})
    angles = {k: [sum(r[k] == i for r in dev) for i in range(6)] for k in ("red_bin", "green_bin", "turn_bin")}
    strata = {seed: [sum(r["seed"] == seed and bisect_right(range(-75, 90, 15), r["turn_deg"]) == i for r in dev)
                      for i in range(12)] for seed in range(9317, 9321)}
    pairs = [("red_xy", "red_bin"), ("green_xy", "green_bin"), ("red_bin", "green_bin"), ("rel_xy", "turn_bin")]
    return dict(replay_left=sum(r["dx_m"] < 0 for r in train),
                replay_success=sum(r["replay_success"] for r in train),
                replay_dx_mm=[min(r["dx_m"] for r in train)*1000, max(r["dx_m"] for r in train)*1000],
                replay_max_abs_turn_deg=max(abs(r["turn_deg"]) for r in train),
                replay_occupied_oob=position(train), D_occupied_oob=position(dev),
                D_by_side=by_side, D_angles=angles, D_signed_15_deg_by_seed=strata,
                D_joint_nonempty={"*".join(p): occupied(dev, *p) for p in pairs})


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build(dataset, report, batches, evidence):
    from scripts.diagnostics import house_xy_yaw_audit as audit, house_xy_yaw_rollout as run
    from scripts.diagnostics.house_yaw_seed_audit import GROUPS, MODES

    geom, cfg = audit.constants()

    def pose(state):
        p = run.from_state(state, geom)
        return [*p["red"]["xy_m"], *p["green"]["xy_m"], p["red"]["yaw_deg"], p["green"]["yaw_deg"]]

    check(run.replay.digest(report) == REPORT, "wrong common replay report")
    recorded, digests = run.replay.read_dataset(dataset)
    data = json.loads(report.read_bytes())
    check(data["dataset_hashes"] == digests and data["complete"] and data["start_mode"] == "common"
          and data["warmup_steps"] == 5 and len(recorded) == 55, "wrong demonstrations")
    results = []
    for e in data["episodes"]:
        i, start = e["episode_index"], e["start"]
        origin = recorded[i]
        check(e["valid"] and run.evidence.sha256(origin["action"].tobytes()) == e["action_sha256"]
              and all(start["reset"]["object_position"][k][:2] == origin[k][0, :2].tolist()
                      for k in run.replay.BLOCKS), "demonstration mismatch")
        measured = pose(start)
        # Parquet has root XYZ but no orientations. Nominal rotations are a cross-check only.
        nominal = pose(dict(object_position={k: origin[k][0] for k in run.replay.BLOCKS},
                            object_quat_wxyz=dict(red_block=cfg.RED_FLAT_BASE_ROT_WXYZ,
                                                 green_block=cfg.GREEN_FLAT_TOP_ROT_WXYZ)))
        for k in ("side", "red_xy", "green_xy", "rel_xy"):
            check(features(*measured)[k] == features(*nominal)[k], "estimated position cell differs")
        results.append(row("train_replay", "", i, measured, replay=int(e["final_sustained_ok"])))

    # The published audits bind each result to its physical trace. Read no rollout images or labels.
    import numpy as np

    groups = {seed: prefix+"d" for prefix, seed in GROUPS}
    names = dict(MODES)
    cases = {}
    for file in ("xy-yaw-rollouts.csv", "xy-yaw-d-seeds.csv"):
        for r in read_csv(evidence / file):
            if r["variant"] != "D":
                continue
            seed, i, mode = int(r.get("pilot_seed", 9317)), int(r["index"]), r["mode"]
            key = (seed, i)
            check(key in D_IDS and mode in names and mode not in cases.setdefault(key, {}), "unexpected D row")
            folder = "yaw"+names[mode]+"48" if seed == 9317 else groups[seed]+names[mode]
            path = batches / folder / f"ep{i:03d}.npz"
            check(run.replay.digest(path) == r["trace_sha256"], "trace mismatch")
            with np.load(path, allow_pickle=False) as t:
                check(t["case_id"].item() == r["case_id"] and t["step"][0] == 0
                      and t["episode_step"][0] == 5, "wrong case or start tick")
                check(int(audit.longest(run.replay.stacked(t)[1:]) >= 30) == int(r["success"]),
                      "published outcome differs from trace")
                state = {field: {k+"_block": t[k+suffix][0] for k in ("red", "green")}
                         for field, suffix in (("object_position", "_position"),
                                               ("object_quat_wxyz", "_quat_wxyz"))}
                cases[key][mode] = (pose(state), int(r["success"]))
    check(set(cases) == D_IDS, "incomplete D study")
    for (s, i), arms in sorted(cases.items()):
        check(arms.keys() == names.keys(), "incomplete method triple")
        values = [features(*p) for p, _ in arms.values()]
        check(all(len({r[k] for r in values}) == 1 for k in
                  ("side", "red_xy", "green_xy", "rel_xy", "red_bin", "green_bin", "turn_bin")),
              "cannot share one row across different cells")
        results.append(row("D_rgb", s, i, arms["rgb"][0], **{k: v[1] for k, v in arms.items()}))
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path)
    p.add_argument("--dataset", type=Path)
    p.add_argument("--replay-report", type=Path)
    p.add_argument("--batches", type=Path)
    p.add_argument("--evidence", type=Path, default=Path("docs/advanced-level/evidence"))
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    inputs = [args.dataset, args.replay_report, args.batches, args.out]
    if args.csv and not any(inputs):
        rows = read_csv(args.csv)
    elif not args.csv and all(inputs):
        rows = build(args.dataset, args.replay_report, args.batches, args.evidence)
    else:
        p.error("Specify either --csv or --dataset, --replay-report, --batches and --out")
    print(json.dumps(summary(rows), indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
