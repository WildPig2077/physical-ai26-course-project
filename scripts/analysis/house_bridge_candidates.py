"""Enumerate the existing 64 refined-grasp alternatives after a gap-only refusal.

Run as a module on the unpatched controller with --weights V4 --out FILE CTRL62 CTRL70.
Input launches must contain exactly one audited 440-step refusal each. This
post-selection diagnostic cannot execute a command or change an outcome.
A blank distance means that the planner or wrist check rejected the candidate.
"""
import argparse
import csv
from pathlib import Path

import numpy as np

from scripts.diagnostics.house_righting import grasp_dwell as gd, recovery_compare as review

audit = review.audit


def candidates(model, q, pose, angles):
    """Same nominal plans, wrist, hull, order and thresholds as grasp_dwell.plan."""
    red, green = pose["red"], pose["green"]
    gr, gg = angles
    dr, dg = (gd.base.push._axes(yaw)[0, :2] for yaw in angles)
    first = -np.sign((np.asarray(green["xy_m"])-red["xy_m"]) @ dr) or 1.
    cache = {}
    selected = False
    for opened, offsets in ((True, range(2, 17, 2)), (False, range(8, 19, 2))):
        patterns = ((215, 0),) if opened else ((205, 3), (199, 3), (193, 3), (191, 2))
        for distance in offsets:
            for shift in (float(first*distance), float(-first*distance)):
                if shift not in cache:
                    try:
                        cache[shift] = gd.base.planner.plan(model, q, red["xy_m"]+.001*shift*dr,
                            green["xy_m"]+.001*shift*dg, red["yaw_deg"], green["yaw_deg"])
                    except ValueError:
                        cache[shift] = (None, {})
                cmd, check = cache[shift]
                planned = cmd is not None and check["ok"]
                wrist = planned and check["selected_yaw_deg"] == [gr, gg]
                for begin, dwell in patterns:
                    gap = roof = table = switches = None
                    eligible = False
                    if wrist:
                        trial = gd._wave(cmd, begin, dwell)
                        gap, roof, table = gd.sweep(q, trial, pose, gr)
                        audit.require(np.isfinite([gap, roof, table]).all(), "nonfinite sweep")
                        switches = int(np.count_nonzero(np.diff(trial[:, 7])))
                        eligible = gap >= 5.5 and min(roof, table) >= gd.base.PAD*1000
                    yield dict(mode="open" if opened else "narrow", shift_mm=shift, begin=begin,
                               dwell=dwell, planner_ok=int(planned), wrist_ok=int(wrist) if planned else None,
                               switches=switches, bridge_mm=gap, roof_mm=roof, table_mm=table,
                               eligible=int(eligible), first_eligible=int(eligible and not selected))
                    selected |= eligible


def inspect(root, weight):
    trial = audit.load(root/"trial.json")
    seed = trial["seed"]
    audit.require(len(trial["indices"]) == 1, "expected one control per launch")
    checked, = audit.batch(root, "vision", weight, pilot_seed=seed, raise_mm=3,
                           gate_trim=True, recovery=True, refined_handoff=True)
    index = checked["index"]
    folder = root/f"ep{index:03d}"
    audit.require(checked["complete_launch"] and checked["righted_at_440"] and not checked["executed"]
                  and checked["steps"] == 440 and checked["termination"] == "followup_plan_rejected",
                  "not a completed refusal")
    model = audit.yaw.student.VisualIL(weight, expected_version=4).model
    details, _ = review.details((folder, checked, trial["source_sha256"]), model)
    row = audit.load(folder/"summary.json")
    plan = row["followup_plan"]
    audit.require(plan["ok"] is False and plan["violations"] == ["approach_bridge_gap"]
                  and row["grasp_guard"]["open_gap_mm"] < gd.base.PAD*1000
                  and not row["grasp_guard"]["narrow"], "not a gap-only refusal")
    audit.require(audit.yaw.replay.digest(folder/"trace.npz") == details["trace_sha256"], "trace drift")
    with np.load(folder/"trace.npz", allow_pickle=False) as trace:
        q = trace["joint_pos"][440].copy()
    records = [dict(pilot_seed=seed, index=index, candidate=k, **item)
               for k, item in enumerate(candidates(model, q, row["pose_input"], plan["selected_yaw_deg"]), 1)]
    audit.require(len(records) == 64, "candidate inventory")
    print(seed, index, sum(r["eligible"] for r in records), "of 64 nominally eligible")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("controls", type=Path, nargs="+")
    args = parser.parse_args()
    rows = [item for root in args.controls for item in inspect(root.resolve(), args.weights.resolve())]
    audit.require(len({(r["pilot_seed"], r["index"]) for r in rows}) == len(args.controls), "duplicate control")
    with args.out.open("x", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
