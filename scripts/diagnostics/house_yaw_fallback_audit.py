"""Audit three independent, non-ranking 9320-47 local reruns on CPU."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.diagnostics import house_yaw_fallback_rollout as launch
from scripts.diagnostics.house_yaw_fallback_replay import audit, require, retry, run, write


def check_sources(mapping, paths):
    require(set(mapping) == {p.name for p in paths}, "source list")
    for path in paths:
        lf = path.read_bytes().replace(b"\r\n", b"\n")
        require(mapping[path.name] in {run.evidence.sha256(x) for x in (lf, lf.replace(b"\n", b"\r\n"))},
                path.name)


def check(folder, mode, model):
    side = json.loads((folder/"fallback_manifest.json").read_bytes())
    require(side["scope"] == launch.manifest()["scope"] and side["rankable"] is False, "scope")
    check_sources(side["sources"], [Path(m.__file__) for m in (launch, retry, retry.original, run)])
    data = json.loads((folder/"summary.json").read_bytes())
    modules = (run, retry, run.reset, run.reset.pilot, run.reset.replay, run.replay, run.paired,
               run.visual, run.vision, run.contour, run.ik, run.evidence, run.evidence.t039, run.student)
    paths = [Path(m.__file__) for m in modules]
    check_sources(data["source_sha256"], paths + [audit.SIM/p for p in (
        "house_assembly_env_cfg.py", "startup.py", "success.py")])
    require(data["model_sha256"] == run.FROZEN[4][0] and data["task"] == run.paired.TASK
            and data["mode"] == mode and data["seed"] == 9320 and data["indices"] == [47]
            and data["command_count"] == 775 and data["step_dt_s"] == 1/60 and data["aa"] == 2
            and data["max_steps"] == 1200 and data["settle_steps"] == 30
            and data["contact_order"] == list(run.replay.CONTACTS)
            and data["rankable"] is False and data["complete"] and data["invalid_cases"] == 0
            and data["planned_cases"] == data["attempted"] == 1 and data["missing"] == 0, "protocol")
    r, = data["episodes"]
    require(r == json.loads((folder/"episodes.jsonl").read_bytes()) and r["episode"] == 47
            and r["mode"] == mode and r["variant"] == "D", "trial")
    t = audit.verify_trace(folder, r)
    geometry, cfg = audit.constants()
    start = r["start"]
    physical = audit.verify_start(r, t, list(run.reset.cases(9320))[47], geometry, cfg)
    pose = run.from_state(start, geometry) if mode == "gt" else run.from_image(
        t["start_front_rgb"], start["cameras"]["front"], visible=mode == "contour")
    old, before = run.make_plan(retry.original.plan, model, start["joint_pos"], pose)
    cmd, info = run.make_plan(retry.plan, model, start["joint_pos"], pose)
    audit.same(r["pose_input"], pose, "input")
    audit.same(r["plan"], info, "plan")
    n, ok = r["steps"], r["succeeded"]
    require(t["commands"].dtype == t["action"].dtype == np.float32 and cmd.shape == t["commands"].shape
            and np.allclose(t["commands"], cmd, rtol=0, atol=3e-6)
            and np.array_equal(t["action"], t["commands"][np.minimum(np.arange(n), 774)]), "actions")
    rejected = not info["ok"]
    require(r["status"] == ("succeeded" if ok else "failed") and
            data["success_rate"] == data["succeeded"] == int(ok) and data["plan_rejected"] == int(rejected),
            "outcome totals")
    if rejected:
        require(not ok and n == 0 and r["termination_reason"] == "plan_rejected", "rejection")
        metrics, events = {}, {}
    else:
        require((ok and r["termination_reason"] == "sustained_stack") or
                (not ok and n == 1200 and r["termination_reason"] == "timeout"), "stopping rule")
        metrics = run.outcomes(t, geometry, cfg, ok)
        for k, v in metrics.items():
            audit.same(r[k], v, k)
        events = metrics["events"]
    require(data["supported_successes"] == int(metrics.get("verified_physical_end", False)), "load count")
    diff = np.flatnonzero(np.any(old != cmd, axis=1))
    touched = np.flatnonzero((t["contacts"][:, 3:6] > 0).any(axis=1))
    row = dict(seed=9320, index=47, mode=mode, old_ok=int(before["ok"]), new_ok=int(info["ok"]),
               old_turn_deg=before["turn_deg"],
               new_turn_deg=info["turn_deg"], margin_deg=info["min_margin_deg"],
               first_changed_row=int(diff[0]) if diff.size else None,
               last_finger_contact=int(touched[-1]) if touched.size else None,
               first_lift=events.get("first_lift"), first_open_after_close=events.get("first_open_after_close"),
               steps=n, success=int(ok), termination=r["termination_reason"], trace_sha256=r["trace_sha256"])
    for k in ("bilateral_steps", "last_terminal_support_steps", "terminal_roof_load_N", "terminal_table_load_N",
              "verified_physical_end", "warmup_wall_peak_N", "peak_wall_N", "completion_time_s", "cum_jerk_rad_s2"):
        row[k] = metrics.get(k)
    # Measured motion is separate from the feasibility check on planned targets.
    q = t["joint_pos"][:, :7].astype(float)
    v = t["joint_vel"][:, :7].astype(float)
    row.update(measured_margin_deg=float(np.rad2deg(np.minimum(q-retry.arm._LOW, retry.arm._HIGH-q).min())) if n else None,
               measured_peak_rate_ratio=float(np.max(np.abs(v)/retry.RATES)) if n else None,
               measured_j7_max_deg=float(np.rad2deg(q[:, 6].max())) if n else None,
               terminal_red_peak_mm_s=1000*float(t["red_speed_m_s"][-30:].max()) if n >= 30 else None)
    return row, (start["reset"], start["warmup_action"], data["device_name"]), physical


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Parent of gt, rgb and contour")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    require(run.replay.digest(args.model_dir/"model.npz") == run.FROZEN[4][0], "v4 digest")
    model = run.student.VisualIL(args.model_dir, expected_version=4).model
    rows, starts, states = zip(*(check(args.root/m, m, model) for m in ("gt", "rgb", "contour")))
    require(starts[0] == starts[1] == starts[2], "mismatched starts")
    write(rows, args.out)
    print("identical physical starts", len(set(states)) == 1, "CSV SHA256", run.replay.digest(args.out))


if __name__ == "__main__":
    main()
