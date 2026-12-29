"""Audit GT, front-RGB and visible-contour XY/yaw diagnostic runs.

Requires all three complete batches unless --allow-partial is explicit.
Rejected plans and timeouts stay in the denominator. Comparisons are descriptive.
"""
from __future__ import annotations

import argparse
import ast
import csv
import inspect
import json
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.diagnostics import house_xy_yaw_rollout as run
from scripts.diagnostics.house_yaw_commands import plan
from scripts.advanced.house_stability_probe import probe

ev = run.evidence
SIM = Path(run.reset.__file__).resolve().parents[2]/"packages/simulator/src/simulator/tasks/house_assembly"
CASES = list(run.reset.cases(run.SEED))[:48]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def same(actual, expected, where):
    """Match nested scalar reports, allowing for CPU floating-point roundoff."""
    if isinstance(expected, dict):
        require(isinstance(actual, dict) and actual.keys() == expected.keys(), where)
        for k, value in expected.items():
            same(actual[k], value, where+"."+k)
    elif isinstance(expected, list):
        require(isinstance(actual, list) and len(actual) == len(expected), where)
        for a, b in zip(actual, expected):
            same(a, b, where)
    elif isinstance(expected, float):
        require(np.shape(actual) == np.shape(expected) and np.allclose(actual, expected, atol=1e-6, rtol=1e-6), where)
    else:
        require(type(actual) is type(expected) and actual == expected, where)


def constants():
    # Extract the evaluated scalar/tuple constants without importing Isaac.
    wanted = {"GREEN_CENTER_IN_ROOT", "RED_CENTER_IN_ROOT", "GREEN_SPAN_AXIS_R",
              "RED_LONG_BASE_AXIS_R", "MIN_FINGER_OPEN_SUM_M", "MAX_SETTLE_LIN_SPEED_M_S",
              "GREEN_NOMINAL_POS", "RED_NOMINAL_POS", "RED_FLAT_BASE_ROT_WXYZ", "GREEN_FLAT_TOP_ROT_WXYZ"}
    nodes = [n for f in ("success.py", "house_assembly_env_cfg.py") for n in ast.parse((SIM/f).read_bytes()).body]
    c = {n.target.id: ast.literal_eval(n.value) for n in nodes if isinstance(n, ast.AnnAssign)
         and getattr(n.target, "id", None) in wanted}
    return dict(red_block=(c["RED_CENTER_IN_ROOT"], c["RED_LONG_BASE_AXIS_R"]),
                green_block=(c["GREEN_CENTER_IN_ROOT"], c["GREEN_SPAN_AXIS_R"])), SimpleNamespace(**c)


def sources(recorded, mode="gt"):
    """Accept either this checkout or one of the two frozen pilot launchers.

    The original launchers recorded no IK/T039 file hash. Every predicted
    action and each metric is still recomputed from the supplied inputs.
    """
    expected = ("5f5e1078fa18ea0ae80396f3451cf8d92d223f3d423c9aa63335c371d9e14de4" if mode == "contour"
                else "fd2c5ed9ca78333c3002c48d4455cdb72d13ffc9abfec40b267226c799e1cbdd")
    return _sources(recorded, mode, expected)


def _sources(recorded, mode, expected):
    recorded = dict(recorded)
    modules = [run.reset, run.reset.pilot, run.reset.replay, run.replay, run.paired,
               run.visual, run.vision, ev, run.student]
    legacy = recorded.pop("run_yaw.py", None)
    if legacy is not None:
        require(legacy == expected, "unknown pilot launcher")
        if mode == "contour":
            require(recorded.pop("visible.py", None) == ev.sha256(Path(run.contour.__file__).read_bytes()),
                    "changed contour estimator")
    else:
        modules += [run, run.ik, run.contour, ev.t039]
    paths = [Path(m.__file__) for m in modules] + [Path(inspect.getfile(plan))]
    paths += [SIM/name for name in ("startup.py", "success.py", "house_assembly_env_cfg.py")]
    require(set(recorded) == {p.name for p in paths}, "Unexpected source manifest")
    for path in paths:
        raw = path.read_bytes()
        lf = raw.replace(b"\r\n", b"\n")
        require(recorded[path.name] in {ev.sha256(x) for x in (raw, lf, lf.replace(b"\n", b"\r\n"))},
                f"Source mismatch {path.name}")
    return recorded


def verify_start(r, t, spec, geometry, cfg):
    start = r["start"]
    require(ev.fingerprint(start) == r["start_sha256"], "start digest")
    fam, variant, red, green, _ = spec
    require(r["case_id"] == fam["family_id"]+"_"+variant and r["family"] == fam["family_id"]
            and r["variant"] == variant and r["case_seed"] == fam["family_seed"], "family or variant")
    case = dict(lighting=[5000., 5600.], instruction="pick up the triangle and stack it on top of the bridge.")
    initial = start["reset"]
    require(start["warmup_steps"] == 5 and start["warmup_action"] == initial["joint_pos"][:7]+[1.]
            and np.allclose(initial["joint_pos"], [0, np.deg2rad(-34), 0, -3*np.pi/4, 0, np.pi/2, np.pi/4,
                                                   .04, .04], atol=1e-6, rtol=0)
            and not np.any(initial["joint_vel"]),
            "home sequence")
    for name, theta, xyz, q in (("red", red, cfg.RED_NOMINAL_POS, cfg.RED_FLAT_BASE_ROT_WXYZ),
                                ("green", green, cfg.GREEN_NOMINAL_POS, cfg.GREEN_FLAT_TOP_ROT_WXYZ)):
        k = name+"_block"
        goal = r["goals"][k]
        expected = run.reset.target(fam[name+"_center_xy_m"], theta, 0., float(np.float32(xyz[2])),
                                    np.asarray(q, np.float32), *geometry[k])
        same(goal, expected, "case target")
        require(not np.any(initial["object_lin_vel"][k]) and not np.any(initial["object_ang_vel"][k]),
                "nonzero initial velocity")
        case[name+"_xy"] = goal["root_m"][:2]
        err = run.reset.errors(goal, initial["object_position"][k], initial["object_quat_wxyz"][k], *geometry[k])
        require(err["xy_error_mm"] < .05 and abs(err["dz_mm"]) < .05 and err["orientation_error_deg"] < .01
                and abs(err["directed_yaw_error_deg"]) < .01, "changed physical reset")
        for a, b in (("position", "object_position"), ("quat_wxyz", "object_quat_wxyz")):
            require(np.array_equal(t[name+"_"+a][0], start[b][k]), "initial object pose")
    for key in ("joint_pos", "joint_vel"):
        require(np.array_equal(t[key][0], start[key]), "initial joints")
    return ev.validate_start(deepcopy(start), case, fam["family_seed"])


def verify_trace(folder, row):
    i, n = row["episode"], row["steps"]
    path = folder/f"ep{i:03d}.npz"
    require(row["trace_file"] == path.name and run.replay.digest(path) == row["trace_sha256"], "trace hash")
    with np.load(path, allow_pickle=False) as z:
        t = dict(z)
    require(0 <= n <= run.LIMIT and t["case_id"].item() == row["case_id"]
            and t["case_seed"].item() == row["case_seed"] and t["step_dt_s"].item() == 1/60
            and t["contact_order"].tolist() == list(run.replay.CONTACTS)
            and t["camera_order"].tolist() == list(ev.CAMERAS), "trace metadata")
    shape = {k: (n+1,) for k in run.paired.SCALARS}
    shape.update(action=(n, 8), joint_pos=(n+1,9), joint_vel=(n+1,9), contacts=(n+1,7), warmup_contacts=(5,7))
    for name in ("red", "green"):
        shape[name+"_position"] = (n+1,3)
        shape[name+"_quat_wxyz"] = (n+1,4)
    for k, dims in shape.items():
        require(t[k].shape == dims and np.isfinite(t[k]).all(), f"Incomplete {k}")
    require(np.array_equal(t["warmup_contacts"][-1], t["contacts"][0])
            and (t["contacts"][:, 3:] >= 0).all() and (t["warmup_contacts"][:, 3:] >= 0).all()
            and row["warmup_wall_peak_N"] == t["warmup_contacts"][:, 6].max(), "contact continuity")
    require(np.allclose(t["finger_open_sum_m"], t["joint_pos"][:, 7:].sum(axis=1), atol=1e-7, rtol=0),
            "finger trace")
    steps = np.arange(n+1)
    require(np.array_equal(t["step"], steps) and np.array_equal(t["episode_step"], steps+5)
            and np.array_equal(t["camera_frames"], np.tile((steps//2+1)[:, None], (1, 2))), "sample clocks")
    for cam in ev.CAMERAS:
        info = row["start"]["cameras"][cam]
        rgb = t[f"start_{cam}_rgb"]
        with Image.open(folder/f"ep{i:03d}_start_{cam}.png") as image:
            require(info["frame"] == 1 and info["update_period_s"] == 1/30 and
                    rgb.dtype == np.uint8 and rgb.shape == (480,640,3) and np.array_equal(image, rgb)
                    and ev.sha256(rgb.tobytes()) == info["rgb_sha256"], f"changed {cam} RGB")
    return t


def replan(model, row, trace, gt):
    start = row["start"]
    try:
        pose = gt if row["mode"] == "gt" else run.from_image(
            trace["start_front_rgb"], start["cameras"]["front"], visible=row["mode"] == "contour")
        commands, meta = run.make_plan(plan, model, start["joint_pos"], pose)
    except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
        require(row.get("failure_mode") == "planning_error" and row["error"].startswith(type(exc).__name__+":")
                and trace["commands"].shape == (0, 8), "non-reproducible planning exception")
        return "planning_error", {}, None
    same(row["pose_input"], pose, "planner input")
    same(row["plan"], meta, "planner metadata")
    stored = trace["commands"]
    planned = commands if commands is not None else np.empty((0,8), np.float32)
    require(stored.dtype == trace["action"].dtype == np.float32 and stored.shape == planned.shape
            and np.allclose(stored, planned, rtol=0, atol=3e-6)
            and np.array_equal(stored[:,7], planned[:,7]), "recomputed 8D plan")
    error = float(np.abs(planned-stored).max(initial=0))
    if commands is None or meta["ok"] is not True or meta["violations"]:
        return meta.get("reason") or "no_solution", pose, error
    # Compare the archived commands exactly, including all held actions after step 775.
    require(np.array_equal(trace["action"], stored[np.minimum(np.arange(row["steps"]), 774)]), "action mismatch")
    return None, pose, error


def longest(mask):
    edges = np.diff(np.r_[0, mask, 0])
    return int((np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1)).max(initial=0))


def diagnostics(t, geometry, cfg):
    """Support and speed diagnostics only. Never replace the original scoring rule."""
    p = probe(t)
    red, green = [run.actual(t[k+"_position"], t[k+"_quat_wxyz"], geometry[k+"_block"])[0]
                  for k in ("red", "green")]
    require(np.allclose(t["planar_error_m"], np.hypot(t["span_offset_m"], t["thick_offset_m"]), atol=1e-6)
            and np.allclose(np.linalg.norm(red-green, axis=1), np.hypot(t["planar_error_m"], t["up_offset_m"]),
                            atol=1e-6, rtol=1e-6), "pose and scalar trace disagree")
    v = cfg.MAX_SETTLE_LIN_SPEED_M_S
    red, green = t["red_speed_m_s"] < v, t["green_speed_m_s"] < v
    return dict(longest_eligible_steps=longest(p["eligible"]),
                longest_except_red_speed_steps=longest(p["eligible"] & green),
                longest_pass_steps=longest(p["eligible"] & green & red),
                terminal_support_30=bool(p["supported"][-1]),
                terminal_marker_diameter_mm=p["diameter_mm"][-1], terminal_marker_path_mm=p["path_mm"][-1])


def inspect_case(folder, row, model, geometry, thresholds, *, cases=CASES):
    i = row["episode"]
    t = verify_trace(folder, row)
    physical = verify_start(row, t, cases[i], geometry, thresholds)
    gt = run.from_state(row["start"], geometry)
    reject, pose, command_error = replan(model, row, t, gt)
    n, ok = row["steps"], row["succeeded"]
    require(type(ok) is bool and row["status"] == ("succeeded" if ok else "failed"), "invalid outcome")
    if reject:
        require(n == 0 and not ok and row["failure_mode"] == reject and
                row["termination_reason"] == "plan_rejected", "unverified rejection")
        metrics = {}
    else:
        require((ok and row["termination_reason"] == "sustained_stack") or
                (not ok and n == run.LIMIT and row["termination_reason"] == "timeout"), "early termination")
        metrics = run.outcomes(t, geometry, thresholds, ok)
        for key, value in metrics.items():
            same(row[key], value, key)
    record = dict(mode=row["mode"], index=i, case_id=row["case_id"], variant=row["variant"],
                  success=int(ok), failure=reject or metrics.get("failure_mode") or "", steps=n,
                  command_max_abs_error_rad=command_error)
    for name in ("red", "green"):
        est = pose.get(name)
        record[name+"_xy_error_mm"] = None if not est else float(
            1000*np.linalg.norm(np.subtract(gt[name]["xy_m"], est["xy_m"])))
        record[name+"_yaw_error_deg"] = None if not est else run.vision.angle_error(
            gt[name]["yaw_deg"], est["yaw_deg"])
    for key in ("first_success_step", "completion_time_s", "bilateral_steps", "peak_wall_N",
                "last_terminal_support_steps", "verified_physical_end", "peak_bridge_center_drift_mm",
                "planar_error_mm", "yaw_align_deg", "red_tilt_deg", "terminal_roof_load_N",
                "cum_jerk_rad_s2", "rms_jerk_rad_s3"):
        record[key] = metrics.get(key)
    start = row["start"]
    diagnostic = diagnostics(t, geometry, thresholds)
    record.update({k: value if n else None for k, value in diagnostic.items()})
    record.update(warmup_wall_peak_N=float(t["warmup_contacts"][:,6].max()), trace_sha256=row["trace_sha256"])
    key = (start["reset"], start["warmup_action"], physical,
           *(start["cameras"][c]["rgb_sha256"] for c in ev.CAMERAS))
    return record, key


def read_run(mode, folder, model, partial):
    data = json.loads((folder/"summary.json").read_bytes())
    core = sources(data["source_sha256"], mode)
    result = _read_run(mode, folder, model, data, partial, run.SEED, CASES, list(range(48)))
    return result, core


def _read_run(mode, folder, model, data, partial, seed, cases, expected_indices):
    """Verify a launch after the caller validates its source manifest."""
    raw_mode = mode
    if data.get("estimator") is not None:
        require(data["estimator"] == "visible" and mode == "contour" and
                "run_yaw.py" in data["source_sha256"], "wrong estimator")
        raw_mode = "rgb"
    planned = data["indices"]
    batch = data["episodes"]
    logs = [json.loads(line) for line in (folder/"episodes.jsonl").read_bytes().splitlines()]
    require(data["mode"] == raw_mode and data["seed"] == seed and data["task"] == run.paired.TASK
            and data["model_sha256"] == run.FROZEN[4][0] and data["step_dt_s"] == 1/60 and data["aa"] == 2
            and data["max_steps"] == run.LIMIT and data["command_count"] == 775 and data["settle_steps"] == 30
            and data["contact_order"] == list(run.replay.CONTACTS) and not data["rankable"], "run protocol")
    keys = [row["episode"] for row in batch]
    require(planned and all(type(i) is int for i in planned+keys)
            and logs == batch and keys == planned[:len(batch)] and len(set(planned)) == len(planned)
            and set(planned) <= set(expected_indices) and (partial or keys == expected_indices), "incomplete or reordered")
    successes = sum(r["succeeded"] for r in batch)
    require(data["planned_cases"] == len(planned) and data["attempted"] == len(batch)
            and data["missing"] == len(planned)-len(batch) and data["complete"] == (planned == keys)
            and data["invalid_cases"] == 0 and data["succeeded"] == successes
            and data["success_rate"] == successes/len(planned)
            and data["plan_rejected"] == sum(r["termination_reason"] == "plan_rejected" for r in batch)
            and data["supported_successes"] == sum(r.get("verified_physical_end", False) for r in batch),
            "summary counts")
    const, thresholds = constants()
    result = {}
    for row in batch:
        i = row["episode"]
        require(row["mode"] == raw_mode, "foreign policy")
        try:
            result[i] = inspect_case(folder, dict(row, mode=mode), model, const, thresholds, cases=cases)
        except Exception as exc:
            raise ValueError(f"{mode} index {i}: {exc}") from exc
    print(mode, "verified", len(result), "successful", successes, "missing", len(expected_indices)-len(result))
    return result


def merge(*batches):
    """Compare only matching IDs, with separate physical and visual equality."""
    rows = []
    for i in sorted(set().union(*batches)):
        present = [b[i] for b in batches if i in b]
        keys = [v[1] for v in present]
        require(all(k[:2] == keys[0][:2] for k in keys), f"index {i} different reset or home command")
        complete = len(present) == len(batches)
        for record, key in present:
            r = dict(record, paired_design=int(complete))
            for j, name in enumerate(("physics", "front", "wrist"), 2):
                r["identical_"+name] = int(all(k[j] == key[j] for k in keys)) if complete else None
                r["matches_gt_"+name] = int(key[j] == batches[0][i][1][j]) if i in batches[0] else None
            rows.append({k: int(v) if isinstance(v, (bool, np.bool_)) else v for k, v in r.items()})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gt-dir", type=Path)
    parser.add_argument("--rgb-dir", type=Path)
    parser.add_argument("--contour-dir", type=Path)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    require(run.replay.digest(args.model_dir/"model.npz") == run.FROZEN[4][0], "checkpoint digest")
    model = run.student.VisualIL(args.model_dir, expected_version=4).model
    batches, hashes = [], []
    for mode, path in (("gt", args.gt_dir), ("rgb", args.rgb_dir), ("contour", args.contour_dir)):
        if path is None and args.allow_partial:
            batches.append({})
            continue
        require(path is not None, "specify all three directories or --allow-partial")
        verified, source = read_run(mode, path, model, args.allow_partial)
        batches.append(verified)
        hashes.append(source)
    rows = merge(*batches)
    require(rows and all(h == hashes[0] for h in hashes), "empty or unmatched program versions")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("rows", len(rows), "paired cases", len(set.intersection(*(set(b) for b in batches))),
          "CSV SHA256", run.replay.digest(args.out))


if __name__ == "__main__":
    main()
