"""CPU audit of the archived XY+yaw release experiments. No autonomous acceptance claims.

--mode paired expects the eight L40S shards in --data-dir. --mode frozen
expects yawedge48 and q2debug there. The latter used a recorded first RGB frame,
calibration and initial angles, then fresh joint positions at physical step 222.
Run at the repository root with --model-dir pointing to the frozen v4 checkpoint.
The original 30-step success rule and deadline are unchanged. Reported deltas
are adjusted minus baseline. Only matched successes have official Jerk deltas.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.diagnostics import house_xy_yaw_audit as audit, house_xy_yaw_rollout as run
from scripts.diagnostics.house_yaw_commands import arm, plan, RATES

require = audit.require
FROZEN_IDS = [0, 1, 2, 3, 28, 29, 30, 31, 36, 37, 38, 39]
BASE = {"cbase1": range(12), "cbase2": range(12, 24), "bbase": range(24, 40), "bedge": range(40, 48)}
FIX = {"cfix1": range(12), "cfix2": range(12, 24), "bfix1": range(24, 36), "bfix2": range(36, 48)}
RELEASE_SOURCES = {
    "run_release.py": "b8723bc8295f0e3f405124c79b49ff584aa40a4ce5539dcdd556ca956ae488eb",
    "release_height.py": "ade88437f181cf20a33d1113362fc65b347c455384880a2351df13e23a381d33",
    "run_frozen.py": "6c5a399e88a00370cf45c059aa5b125e2936efb66e6f15d5f393fe80ae81fd27",
}
# Bind the archived summaries to their shard names. Each in turn binds every
# trace via SHA-256. The original launchers did not record a GPU UUID.
SUMMARIES = {
    "cbase1": "f283a3382f4e5ca7b82dd4b590f61174651bcc591b8467475cd2760d4fcbc01d",
    "cbase2": "64e799d21f3d4a19aeccabaf74aa0cf61b6e25a7899b2725a2a5b66cbefeb03e",
    "cfix1": "cefe67d9671c24feb2d78f3b6fe261177f019c867fd7b5d4f6d0024a8dd1ed64",
    "cfix2": "bc58f209d6063231dbfc2dc35098a6d2251ead2752facbc53cb974ccf957f743",
    "bbase": "901c4caff6f1ecc5f0bcdb0d0fb9ca6cd98ddfcf078461c15d5e811f60c30ed5",
    "bedge": "fad66bac7bc5c4925f6e504fbb19b5d30282d91f747c2f2727837bb77649b263",
    "bfix1": "d78a6d7c4ab586cbfbdfd04d9bf18ffff691c93f00c52d5ee1d6bc4b27825bc0",
    "bfix2": "c067c760f6c37e2c9a6450a451b444d07b272ab473b3fa1c08361856fe17c27b",
    "yawedge48": "a728761551b56c4f46a653ad5af04d4f3035eb756fa1e6547b4dc31328ef75da",
    "q2debug": "7ff4ccd2e8c95d0492de7c50148dac48304773c37aaa2512d49c0b1091491adb",
}


def profile():
    """Zero-based 60 Hz command rows. First possible change is action step 497."""
    x = np.arange(775)
    u = np.clip(np.minimum((x - 495) / 120, (715 - x) / 60), 0., 1.)
    return u**3 * (10. - 15.*u + 6.*u**2)


def adjust(commands, q222, cap_mm):
    """Rebuild the intervention with only the original plan and seven observed angles."""
    require(cap_mm in (2, 5) and commands.shape == (775, 8) and commands.dtype == np.float32
            and q222.shape == (7,) and np.isfinite(q222).all() and np.isfinite(commands).all(),
            "invalid release inputs")
    q = commands[:, :7].astype(float)
    p, R = arm.forward(q)
    gp, gR = arm.forward(q222[None].astype(float))
    grip = 1000 * (.28 + gp[0, 2] + .1034*gR[0, 2, 2])
    before_open = 1000 * (.28 + p[639, 2] + .1034*R[639, 2, 2])
    # Tracking allowance 4 mm, bridge height 38.554 mm, clearance reserve 2 mm.
    raw = before_open - 4. - 38.554 - 2. - grip
    down = float(np.clip(raw, 0., cap_mm))
    dz = down * profile()
    active = dz > 0
    out = commands.copy()
    if active.any():
        p[:, 2] -= dz / 1000
        out[active, :7] = arm.decode(q[active], p[active], R[active])
    return out, dz, dict(measured_tcp_z_mm=grip, pre_open_command_z_mm=before_open,
                         raw_down_mm=raw, down_mm=down, max_down_mm=float(cap_mm))


def verify_change(t, row, cap):
    base, q = t["base_commands"], t["joint_pos"][222, :7]
    require(np.array_equal(q, t["release_q222_rad"]), "wrong q222")
    calc, dz, meta = adjust(base, q, cap)
    actual = t["commands"]
    require(t["release_down_mm"].shape == (775,) and np.allclose(t["release_down_mm"], dz, atol=1e-8, rtol=0)
            and actual.dtype == np.float32 and actual.shape == calc.shape
            and np.array_equal(actual[dz == 0], base[dz == 0]) and np.array_equal(actual[:, 7], base[:, 7])
            and np.allclose(actual, calc, rtol=0, atol=3e-6), "invalid adjustment")
    info = row["release"]
    require(info["observed_step"] == 222 and info["command_rows"] == [495, 615, 655, 715]
            and all(abs(info[k]-v) < 1e-6 for k, v in meta.items()), "release metadata")
    angles = actual[:, :7].astype(float)
    require((angles > arm._LOW).all() and (angles < arm._HIGH).all()
            and (np.abs(np.diff(angles, axis=0))*60 <= RATES).all(), "command limit")
    return meta["down_mm"]


def manifest(root, shards, cap):
    records, common = {}, None
    for name, ids in shards.items():
        folder = root / name
        file = folder / "summary.json"
        require(name in SUMMARIES and run.replay.digest(file) == SUMMARIES[name], "changed summary "+name)
        data = json.loads(file.read_bytes())
        batch = data["episodes"]
        expected = list(ids)
        passed = sum(r["succeeded"] for r in batch)
        require(data["indices"] == expected == [r["episode"] for r in batch] and not records.keys()&set(ids)
                and batch == [json.loads(x) for x in (folder/"episodes.jsonl").read_bytes().splitlines()],
                "wrong, missing or duplicate episode in "+name)
        protocol = dict(mode="rgb", estimator="visible", seed=run.SEED, task=run.paired.TASK,
                        model_sha256=run.FROZEN[4][0], step_dt_s=1/60, aa=2, rankable=False,
                        max_steps=run.LIMIT, settle_steps=30, command_count=775, contact_order=list(run.replay.CONTACTS),
                        attempted=len(expected), planned_cases=len(expected), complete=True, missing=0, invalid_cases=0,
                        succeeded=passed, success_rate=passed/len(expected), plan_rejected=0,
                        supported_successes=sum(r["verified_physical_end"] for r in batch))
        require(all(data[k] == v for k, v in protocol.items()), "protocol or counts "+name)
        source = dict(data["source_sha256"])
        if cap:
            require(data["adjustment"] == ("q222_frozen_2mm_v1" if cap == 2 else "q222_release_v1"), "mode")
            for key, digest in RELEASE_SOURCES.items():
                if cap == 2 or key != "run_frozen.py":
                    require(source.pop(key, None) == digest, "release source "+key)
            if cap == 2:
                require(data["archive_summary_sha256"] == SUMMARIES["yawedge48"] and not data["autonomous"]
                        and "4090" in data["gpu_model"], "wrong frozen reference")
        else:
            audit.sources(source, "contour")
            source.pop("run_yaw.py")
        require(common is None or common == source, "inconsistent shared code")
        common = source
        records.update({r["episode"]: (folder, r) for r in batch})
    return records, common


def jerk(q):
    """Diagnostic T039 angle integral over a common physical time window."""
    j = np.diff(q[:, :7].astype(float), n=3, axis=0)/(1/60)**3
    return float(np.sqrt(np.mean(j*j, axis=1)).sum()/60)


def measure(t, row, geometry, cfg):
    passed = row["succeeded"]
    n = row["steps"]
    require(type(passed) is bool and row["mode"] == "rgb" and
            ((passed and row["status"] == "succeeded" and row["termination_reason"] == "sustained_stack")
             or (not passed and n == run.LIMIT and row["status"] == "failed" and row["termination_reason"] == "timeout")),
            "incomplete execution")
    require(np.array_equal(t["action"], t["commands"][np.minimum(np.arange(n), 774)]), "executed action")
    for k, val in run.outcomes(t, geometry, cfg, passed).items():
        audit.same(row[k], val, k)
    # Diagnostic only: all other requirements, positive loads, no table or finger support.
    roof, table, floor, left, right, base, _ = t["contacts"].T
    eligible = ((t["step"] >= 641) & (roof > 0) & (table > 0) & (floor == 0) & (left == 0) & (right == 0) & (base == 0)
                & run.replay.stacked(dict(t, red_speed_m_s=np.zeros(n+1))))
    longest = audit.longest(eligible)
    q = t["joint_pos"]
    if passed:
        require(abs(jerk(q)-row["cum_jerk_rad_s2"]) < 1e-7, "angle jerk")
    return dict(result="success" if passed else ("red_speed_only" if longest >= 30 else row["failure_mode"]),
                steps=n, time_s=row["completion_time_s"], jerk_rad_s2=row["cum_jerk_rad_s2"],
                jerk640_643_rad_s2=jerk(q[637:644]), red_speed640_mm_s=float(t["red_speed_m_s"][640])*1000,
                corner641_mm=float(t["lowest_gap_m"][641])*1000, hold_steps=audit.longest(run.replay.stacked(t)[1:]),
                red_speed_fail_steps=int((eligible & (t["red_speed_m_s"] >= cfg.MAX_SETTLE_LIN_SPEED_M_S)).sum()),
                support_steps_of_30=row["last_terminal_support_steps"],
                wall_peak_N=max(row["warmup_wall_peak_N"], row["peak_wall_N"]))

def plan_source(original, old, row, live, cap):
    """Select the declared observation, never silently fall back to a different camera."""
    if cap == 2:
        require(np.array_equal(live["frozen_front_rgb"], old["start_front_rgb"]), "substituted frozen RGB")
        return original, old
    require(cap == 5 and "frozen_front_rgb" not in live, "invalid live RGB record")
    return row, live


def compare(i, baseline, adjusted, cap, model, geometry, cfg):
    first, original = baseline
    second, row = adjusted
    old, t = audit.verify_trace(first, original), audit.verify_trace(second, row)
    starts = [audit.verify_start(r, v, audit.CASES[i], geometry, cfg) for r, v in ((original, old), (row, t))]
    require(all(original["start"][k] == row["start"][k] for k in ("reset", "warmup_action")), "different reset")
    rejected, _, _ = audit.replan(model, dict(original, mode="contour"), old, None)
    require(not rejected, "invalid baseline")

    # In frozen mode ONLY the reference frame, its calibration and q0 enter the base plan.
    src, src_trace = plan_source(original, old, row, t, cap)
    camera = src["start"]["cameras"]["front"]
    pose = run.from_image(src_trace["start_front_rgb"], camera, visible=True)
    base, meta = run.make_plan(plan, model, src_trace["joint_pos"][0], pose)
    audit.same(row["pose_input"], pose, "RGB input")
    audit.same(row["plan"], meta, "original plan")
    stored = t["base_commands"]
    require(meta.get("ok") and not meta["violations"] and stored.shape == (775, 8)
            and np.allclose(stored, base, rtol=0, atol=3e-6) and np.array_equal(stored[:, 7], base[:, 7]),
            "base plan mismatch")
    down = verify_change(t, row, cap)
    same_actions = np.array_equal(t["action"][:496], old["action"][:496])
    same_q = np.array_equal(t["joint_pos"][:497, :7], old["joint_pos"][:497, :7])
    same_state = all(np.array_equal(t[k][:497], old[k][:497]) for k in (
        "joint_pos", "joint_vel", "red_position", "red_quat_wxyz", "green_position", "green_quat_wxyz",
        "red_speed_m_s", "green_speed_m_s", "warmup_contacts", "contacts"))
    if cap == 2:
        require(same_actions and np.array_equal(stored, old["commands"])
                and row["prefix"]["same_physical_prefix"] == same_state, "incorrect frozen input or prefix")
        audit.same(row["frozen_input"], dict(original_trace_sha256=original["trace_sha256"],
                   front_rgb_sha256=camera["rgb_sha256"], q0=src["start"]["joint_pos"],
                   command_sha256=run.evidence.sha256(stored.tobytes()),
                   calibration={k: camera[k] for k in ("pos_m", "quat_wxyz", "intrinsics")}), "frozen input")
    a, b = measure(old, original, geometry, cfg), measure(t, row, geometry, cfg)
    n = min(a["steps"], b["steps"])
    both = original["succeeded"] and row["succeeded"]
    return dict(index=i, case_id=row["case_id"], source="archived_rgb" if cap == 2 else "live_rgb",
                cap_mm=cap, down_mm=down, same_initial_physics=int(starts[0] == starts[1]),
                same_live_front=int(np.array_equal(t["start_front_rgb"], old["start_front_rgb"])),
                same_live_wrist=int(np.array_equal(t["start_wrist_rgb"], old["start_wrist_rgb"])),
                same_actions_to496=int(same_actions), same_arm_to496=int(same_q), same_state_to496=int(same_state),
                max_q222_delta_rad=float(np.abs(t["joint_pos"][222, :7]-old["joint_pos"][222, :7]).max()),
                **{"base_"+k: v for k, v in a.items()}, **{"adjusted_"+k: v for k, v in b.items()},
                delta_success=int(row["succeeded"])-int(original["succeeded"]),
                delta_jerk_rad_s2=b["jerk_rad_s2"]-a["jerk_rad_s2"] if both else None,
                common_steps=n, delta_common_jerk_rad_s2=jerk(t["joint_pos"][:n+1])-jerk(old["joint_pos"][:n+1]))


def audit_all(root, model_dir, mode):
    require(run.replay.digest(model_dir/"model.npz") == run.FROZEN[4][0], "wrong checkpoint")
    model = run.student.VisualIL(model_dir, expected_version=4).model
    cap, ids = (2, FROZEN_IDS) if mode == "frozen" else (5, list(range(48)))
    base, sources = manifest(root, {"yawedge48": range(48)} if cap == 2 else BASE, 0)
    fix, changed = manifest(root, {"q2debug": ids} if cap == 2 else FIX, cap)
    require(sources == changed and sorted(base) == list(range(48)) and sorted(fix) == ids, "incomplete pairing")
    geometry, cfg = audit.constants()
    rows = []
    for i in ids:
        try:
            rows.append(compare(i, base[i], fix[i], cap, model, geometry, cfg))
        except Exception as exc:
            raise ValueError(f"episode {i}: {exc}") from exc
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--mode", choices=["paired", "frozen"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = audit_all(args.data_dir, args.model_dir, args.mode)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 9) if isinstance(v, float) else v for k, v in row.items()})
    print(args.mode, len(rows), "cases, CSV SHA256", run.replay.digest(args.out))


if __name__ == "__main__":
    main()
