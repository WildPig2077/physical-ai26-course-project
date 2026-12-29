"""CPU check of the fixed 21-case RGB gap diagnostic. Scores stay separate."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from scripts.diagnostics import house_xy_yaw_audit as audit
from scripts.diagnostics import house_yaw_gap_rollout as launch

select, run, require = launch.selection, launch.run, audit.require
cov = select.cov


def measured(start, geometry):
    # Only after the original RGB plan and score have been checked.
    p = run.from_state(start, geometry)
    return (*p["red"]["xy_m"], *p["green"]["xy_m"], p["red"]["yaw_deg"], p["green"]["yaw_deg"])


def verify_group(folder, seed, indices, model, nominal):
    data = json.loads((folder/"summary.json").read_bytes())
    require(data["mode"] == "rgb" and data["indices"] == indices and data.get("estimator") is None
            and data["complete"] and data["device_name"] and "run_yaw.py" not in data["source_sha256"],
            "wrong group")
    sources = audit.sources(data["source_sha256"], "rgb")
    cases = list(run.reset.cases(seed))[:48]
    verified = audit._read_run("rgb", folder, model, data, False, seed, cases, indices)
    geometry, _ = audit.constants()
    rows = []
    for episode in data["episodes"]:
        i = episode["episode"]
        spec = nominal[seed, i]
        record = verified[i][0]
        require(record["variant"] == "D" and spec["family_seed"] == episode["case_seed"], "wrong D case")
        pose = measured(episode["start"], geometry)
        features = cov.features(*pose)
        before = (spec["rel_xy"], spec["turn_bin"])
        after = (features["rel_xy"], features["turn_bin"])
        row = dict(seed=seed, index=i, family_seed=spec["family_seed"],
                   nominal_rel_xy=before[0], nominal_turn_bin=before[1], rel_xy=after[0], turn_bin=after[1],
                   same_cell=int(before == after), **dict(zip(cov.POSE, pose)),
                   turn_deg=features["turn_deg"], termination=episode["termination_reason"])
        row["plan_violations"] = "|".join(episode.get("plan", {}).get("violations", []))
        row["red_peak_last30_mm_s"] = row["red_speed_fail_last30"] = row["other_conditions_last30"] = None
        if episode["steps"] >= 30:
            # Isolate one speed condition for diagnosis only. Keep the score from _read_run.
            t = audit.verify_trace(folder, episode)
            speed = t["red_speed_m_s"][-30:]
            row["red_peak_last30_mm_s"] = 1000 * float(speed.max())
            row["red_speed_fail_last30"] = int((speed >= .015).sum())
            other = run.replay.stacked(dict(t, red_speed_m_s=np.zeros_like(t["red_speed_m_s"])))
            row["other_conditions_last30"] = int(other[-30:].sum())
        for name in ("success", "failure", "steps", "bilateral_steps", "last_terminal_support_steps",
                     "verified_physical_end", "longest_pass_steps", "longest_except_red_speed_steps",
                     "completion_time_s", "cum_jerk_rad_s2", "peak_wall_N", "red_yaw_error_deg",
                     "green_yaw_error_deg", "trace_sha256"):
            row[name] = record[name]
        rows.append(row)
    return rows, (data["device_name"], sources)


def verify(root, selection, model_dir):
    groups = launch.designs(selection)
    nominal = {(r["seed"], r["index"]): r for r in select.select()}
    manifest = json.loads((root/"selection.json").read_bytes())
    require(manifest["selection_sha256"] == launch.PIN and manifest["groups"] == [list(g) for g in groups]
            and manifest["rankable"] is False and manifest["mode"] == "rgb", "wrong selection manifest")
    paths = [Path(m.__file__) for m in (launch, select, cov)]
    require(set(manifest["sources"]) == {p.name for p in paths}, "gap source list")
    for p in paths:
        lf = p.read_bytes().replace(b"\r\n", b"\n")
        require(manifest["sources"][p.name] in {run.evidence.sha256(x) for x in (lf, lf.replace(b"\n", b"\r\n"))},
                p.name)
    require(run.replay.digest(model_dir/"model.npz") == run.FROZEN[4][0], "v4 model")
    model = run.student.VisualIL(model_dir, expected_version=4).model
    rows, protocols = [], []
    require({p.name for p in root.iterdir() if p.is_dir() and p.name.isdigit()} ==
            {str(s) for s, _ in groups}, "unexpected or absent group")
    for seed, indices in groups:
        records, protocol = verify_group(root/str(seed), seed, indices, model, nominal)
        rows.extend(records)
        protocols.append(protocol)
    require(all(p == protocols[0] for p in protocols), "device model or sources differ")
    require([(r["seed"], r["index"]) for r in rows] == list(nominal), "missing or repeated case")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--selection", type=Path, required=True)
    p.add_argument("--model-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    rows = verify(args.root, args.selection, args.model_dir)
    with args.out.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    missed = select.missing(select.DEFAULT) - {(r["rel_xy"], r["turn_bin"]) for r in rows}
    print("attempts", len(rows), "same cell", sum(r["same_cell"] for r in rows), "unfilled", sorted(missed),
          "successes", sum(r["success"] for r in rows), "CSV SHA256", run.replay.digest(args.out))


if __name__ == "__main__":
    main()
