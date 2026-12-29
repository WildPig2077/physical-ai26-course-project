"""Rebuild the complete side-start table from validated traces, never from a scores file.

The run names match the archived shards. For public reruns, create one directory
per group (e.g. b-vision-3) and omit --legacy. Device identity for old recordings
comes from experiment logs, not from the policy.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from . import audit

# Repeated observations of 24 cases, followed by a separate set of 24 new cases.
GROUPS = {
    "c-hold-0": (9317, "hold", 0, ("chold1", "chold2")),
    "a-known-0": (9317, "known", 0, ("e1known",)),
    "a-vision-0": (9317, "vision", 0, ("e1vision",)),
    "b-vision-0": (9317, "vision", 0, ("below1", "below2")),
    "c-known-2": (9317, "known", 2, ("cknown1", "cknown2")),
    "b-vision-2": (9317, "vision", 2, ("bhigh1", "bhigh2")),
    "b-vision-3": (9317, "vision", 3, ("bplus31", "bplus32")),
    "b-vision-4": (9317, "vision", 4, ("bplus41", "bplus42")),
    "a-vision-3": (9317, "vision", 3, ("aplus31", "aplus32")),
    "b-new-3": (9318, "vision", 3, ("bnew31", "bnew32")),
}
COLS = ("group", "pilot_seed", "family_seed", "index", "roll_deg", "kind", "assigned_raise_mm",
        "plan_ok", "rejection", "gate_step", "pushed", "first_touch", "first_tip_mm",
        "phase1_unsafe", "alarms", "clean_push_righted", "visual_state", "executed",
        "termination", "steps", "stacked", "supported_30", "final_peak_red_mm_s",
        "final_peak_green_mm_s", "pair_error_mm", "yaw_error_deg",
        "wall_N", "arm_table_N", "arm_bridge_N", "self_N", "warmup_wall_N")


def trial_rows(root, group, model, legacy):
    seed, kind, mm, shards = GROUPS[group]
    rows = []
    for folder in shards if legacy else [group]:
        rows.extend(audit.batch(root/folder, kind, model, legacy=legacy, raise_mm=mm, pilot_seed=seed))
    audit.require([r["index"] for r in rows] == list(range(56, 80)), "missing, duplicate or reordered cases")
    specs = audit.case_specs(list(range(56, 80)), pilot_seed=seed)
    for r in rows:
        audit.require(r["complete_launch"] and r["pilot_seed"] == seed and
                      r["kind"] == kind and r["assigned_raise_mm"] == mm, "wrong arm")
        f, _, _, _, roll = specs[r["index"]]
        result = dict(r, group=group, family_seed=f["family_seed"], roll_deg=int(roll))
        yield {key: result[key] for key in COLS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    audit.require(not args.out.exists(), "use a new output")
    rows = []
    for group in GROUPS:
        part = list(trial_rows(args.root, group, args.model_dir/"model.npz", args.legacy))
        rows.extend(part)
        print(group, len(part), {k:sum(r[k] for r in part)
                                for k in ("pushed", "clean_push_righted", "stacked", "supported_30")}, flush=True)
    with args.out.open("x", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=COLS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
