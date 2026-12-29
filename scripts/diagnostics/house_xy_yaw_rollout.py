"""Upright XY+yaw development pilot. Run at the repository root.

Three input conditions, one shared path planner. No fitting, held-out split,
post-start visual correction or rollout video. Failures remain in the denominator.
"""
from __future__ import annotations

import argparse
import inspect
import json
import sys
import traceback
from pathlib import Path

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced import eval_house_visual_il as visual, house_visual_il as student
from scripts.advanced import house_assembly_evidence as evidence
from scripts.advanced.verify_house_visual_il import FROZEN
from scripts.diagnostics import house_xy_yaw_reset as reset, house_xy_yaw_vision as vision
from scripts.diagnostics import house_replay_data as replay
from scripts.diagnostics import house_xy_yaw_contour as contour, house_xy_yaw_ik as ik

paired = reset.paired
SEED = 9317
D_SEEDS = (9318, 9319, 9320)
D_INDICES = tuple(range(3, 48, 4))
LIMIT = 1200


def native(x):
    """JSON-safe metadata, including diagnostic IK errors with nonfinite residuals."""
    if isinstance(x, (np.ndarray, np.generic)):
        return native(x.tolist())
    if isinstance(x, (tuple, list)):
        return [native(v) for v in x]
    if isinstance(x, dict):
        return {str(k): native(v) for k, v in x.items()}
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


def actual(pos, quat, constants):
    """Geometric centres and horizontal long axes from measured root poses."""
    q = np.asarray(quat, float)
    norm = np.linalg.norm(q, axis=-1, keepdims=True)
    if q.shape[-1:] != (4,) or not np.isfinite(norm).all() or np.any(norm < 1e-10):
        raise ValueError("Invalid root quaternion")
    q = q/norm
    v = q[..., 1:]

    def rotate(a):
        return a + 2*np.cross(v, q[..., :1]*a + np.cross(v, a))

    center = np.asarray(pos, float) + rotate(constants[0])
    long_axis = rotate(constants[1])
    yaw = np.degrees(np.arctan2(long_axis[..., 1], long_axis[..., 0])) % 180.
    return center, yaw


def from_state(state, constants):
    result = {}
    for key in replay.BLOCKS:
        center, yaw = actual(state["object_position"][key], state["object_quat_wxyz"][key], constants[key])
        result[key.split("_")[0]] = dict(xy_m=center[:2].tolist(), yaw_deg=float(yaw))
    return result


def from_image(front, calibration, *, visible=False):
    # Do not pass the case, instance labels, measured transforms or reset goals.
    estimate = contour.estimate if visible else vision.estimate
    return estimate(front, **{k: calibration[k] for k in ("pos_m", "quat_wxyz", "intrinsics")})


def make_plan(plan, model, q0, pose):
    red, green = pose["red"], pose["green"]
    if red is None or green is None:
        return None, {"reason": "missing_color"}
    cmd, meta = plan(model, np.array(q0, dtype=float), np.array(red["xy_m"], dtype=float),
                     np.array(green["xy_m"], dtype=float), float(red["yaw_deg"]), float(green["yaw_deg"]))
    if cmd is None:
        return None, native(meta)
    if (cmd.shape != (775, 8) or cmd.dtype != np.float32 or not np.isfinite(cmd).all()
            or not np.isin(cmd[:, 7], [-1., 1.]).all()):
        raise ValueError("Invalid 775 x 8 float32 plan")
    return cmd, native(meta)


def outcomes(trace, constants, success, reached):
    n = len(trace["action"])
    touches = trace["contacts"]
    if not np.array_equal(trace["step"], np.arange(n+1)) or touches.shape != (n+1, 7):
        raise ValueError("Missing physical samples")
    # Confirm the online stopping step with the shared offline predicate.
    hold = np.convolve(replay.stacked(trace)[1:].astype(int), np.ones(30, int), mode="valid") if n >= 30 else []
    hits = np.flatnonzero(np.asarray(hold) == 30)+30
    if bool(hits.size) != reached or (reached and int(hits[0]) != n):
        raise ValueError("First sustained success disagrees with trace")
    events, failure = evidence.events(trace, success.MIN_FINGER_OPEN_SUM_M, reached)
    result = dict(events=events, failure_mode=failure, first_success_step=n if reached else None,
                  **visual.contact_report(touches, trace["warmup_contacts"], reached),
                  **evidence.score_trace(trace, 1/60, reached))
    for name in ("red", "green"):
        center, yaw = actual(trace[name+"_position"], trace[name+"_quat_wxyz"], constants[name+"_block"])
        result[name+"_final_center_m"] = center[-1].tolist()
        result[name+"_final_yaw_deg"] = float(yaw[-1])
        if name == "green":
            drift = np.linalg.norm(center[:, :2]-center[0, :2], axis=1)
            result["peak_bridge_center_drift_mm"] = float(drift.max()*1000)
    for key in ("planar_error", "support_gap", "lowest_gap", "span_offset", "thick_offset", "up_offset"):
        result[key+"_mm"] = float(trace[key+"_m"][-1]*1000)
    for key in ("yaw_align_deg", "red_tilt_deg", "green_tilt_deg"):
        result[key] = float(trace[key][-1])
    return result


def run_one(env, args, row, spec, contacts, startup, success, constants, plan, model):
    import torch
    from simulator.utils.rollout_log import asset_pose

    out, index = args.out_dir, row["episode"]
    obs = reset.run_case(env, spec, index, out, contacts, startup, constants)
    start = obs["state"]
    start["robot_base"] = asset_pose(env.scene, "robot", 0)
    start["cameras"] = {name: {k: v for k, v in data.items() if k != "blocks"}
                        for name, data in obs["cameras"].items()}
    first = {name: paired._rgb(env.scene[name]) for name in evidence.CAMERAS}
    for name, rgb in first.items():
        if evidence.sha256(rgb.tobytes()) != start["cameras"][name]["rgb_sha256"]:
            raise ValueError("First RGB changed before inference")
    row.update(start=start, goals=obs["goals"], start_sha256=evidence.fingerprint(start),
               warmup_wall_peak_N=max(f[6] for f in obs["forces_N"]))
    success.reset_stability_counter(env)
    samples, executed = [], []

    def observe(metrics):
        sample = paired._sample(env, metrics)
        sample["contacts"] = contacts.sample()[0].clone()
        samples.append(sample)

    observe(success.house_stack_metrics(env))
    commands, reached = None, False
    try:
        if args.mode == "gt":
            pose = from_state(start, constants)
        else:
            pose = from_image(first["front"], start["cameras"]["front"], visible=args.mode == "contour")
        row["pose_input"] = pose
        commands, meta = make_plan(plan, model, start["joint_pos"], pose)
        row["plan"] = meta
        if commands is None or meta.get("ok") is not True or meta.get("violations"):
            row.update(status="failed", failure_mode=meta.get("reason") or "no_solution",
                       termination_reason="plan_rejected")
    except Exception as exc:
        row.update(status="failed", failure_mode="planning_error", termination_reason="plan_rejected",
                   error=f"{type(exc).__name__}: {exc}")

    if row.get("termination_reason") != "plan_rejected":
        # One frozen plan. No subsequent pose or visual updates.
        actions = torch.tensor(commands, device=env.device)
        try:
            for i in range(LIMIT):
                act = actions[min(i, len(actions)-1)].clone()
                _, _, done, timeout, _ = env.step(act.unsqueeze(0).clone())
                if bool(done[0]) or bool(timeout[0]):
                    raise ValueError("Unexpected automatic reset")
                reached = bool(success.update_house_stability(env, settle_steps=30)[0])
                if bool(env._house_assembly_measurement_invalid[0]):
                    raise ValueError("Incomplete physical measurements")
                observe(env._house_assembly_metrics)
                executed.append(act)
                if reached:
                    break
            row.update(status="succeeded" if reached else "failed",
                       termination_reason="sustained_stack" if reached else "timeout")
        except Exception as exc:
            row.update(status="invalid", failure_mode="measurement_error",
                       termination_reason="incomplete_rollout", error=f"{type(exc).__name__}: {exc}")

    trace = paired._trace(samples, executed)
    trace["warmup_contacts"] = np.asarray(obs["forces_N"], dtype=np.float32)[:, :7]
    path = out/f"ep{index:03d}.npz"
    proposal = commands if commands is not None else np.empty((0, 8), np.float32)
    np.savez_compressed(path, **trace, commands=proposal, case_id=row["case_id"], case_seed=row["case_seed"],
                        step_dt_s=env.step_dt, contact_order=replay.CONTACTS, camera_order=evidence.CAMERAS,
                        start_front_rgb=first["front"], start_wrist_rgb=first["wrist"])
    row.update(trace_file=path.name, trace_sha256=replay.digest(path), steps=len(executed))
    if row["termination_reason"] in ("sustained_stack", "timeout"):
        row.update(outcomes(trace, constants, success, reached))
        row["succeeded"] = reached


def save(out, header, records):
    n = len(header["indices"])
    passed = sum(r["succeeded"] for r in records)
    result = dict(header, episodes=records, planned_cases=n, attempted=len(records), missing=n-len(records),
                  succeeded=passed, success_rate=passed/n, complete=len(records)==n,
                  invalid_cases=sum(r["status"]=="invalid" for r in records),
                  plan_rejected=sum(r.get("termination_reason")=="plan_rejected" for r in records),
                  supported_successes=sum(r.get("verified_physical_end", False) for r in records))
    replay.write_json(out/"summary.json", native(result))


def pilot_indices(seed, indices=None):
    """Keep all original upright cases. Extra seeds are D-only development trials."""
    if type(seed) is not int or seed not in (SEED, *D_SEEDS):
        raise ValueError("Unknown development seed")
    allowed = range(48) if seed == SEED else D_INDICES
    selected = list(allowed if indices is None else indices)
    if (not selected or not all(type(i) is int and i in allowed for i in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError("Require distinct upright indices for this seed")
    return selected


def evaluate(env, args, startup, success, plan, model):
    import torch

    if env.step_dt != env.physics_dt or not np.isclose(env.step_dt, 1/60):
        raise ValueError("Expected one 60 Hz physics step per command")
    env.reset(seed=args.pilot_seed)
    contacts = reset.replay.Contacts(env)
    constants = dict(green_block=(success.GREEN_CENTER_IN_ROOT, success.GREEN_SPAN_AXIS_R, 0.),
                     red_block=(success.RED_CENTER_IN_ROOT, success.RED_LONG_BASE_AXIS_R, 0.))
    cases = list(reset.cases(args.pilot_seed))[:48]
    modules = [reset, reset.pilot, reset.replay, replay, paired, visual, vision, contour, ik,
               evidence, evidence.t039, student, startup, success]
    files = [__file__, inspect.getfile(plan), inspect.getfile(type(env.cfg)), *(m.__file__ for m in modules)]
    header = dict(scope="Upright XY+yaw diagnostic. Not a student acceptance run.", rankable=False,
                  device_name=torch.cuda.get_device_name(env.device) if str(env.device).startswith("cuda") else "cpu",
                  mode=args.mode, indices=args.indices, seed=args.pilot_seed, task=paired.TASK, step_dt_s=env.step_dt,
                  model_sha256=replay.digest(args.model_dir/"model.npz"), command_count=775, max_steps=LIMIT,
                  settle_steps=30, aa=env.sim.get_setting("/rtx/post/aa/op"), contact_order=replay.CONTACTS,
                  source_sha256={Path(p).name: replay.digest(Path(p)) for p in files})
    records = []
    save(args.out_dir, header, records)
    with (args.out_dir/"episodes.jsonl").open("x", encoding="utf8") as log, torch.no_grad():
        for index in args.indices:
            spec = cases[index]
            f, v = spec[:2]
            row = dict(episode=index, family=f["family_id"], variant=v, case_id=f["family_id"]+"_"+v,
                       case_seed=f["family_seed"], mode=args.mode, status="invalid", succeeded=False, steps=0)
            try:
                run_one(env, args, row, spec, contacts, startup, success, constants, plan, model)
            except Exception as exc:
                traceback.print_exc()
                row.update(status="invalid", succeeded=False, termination_reason="evidence_error",
                           failure_mode="invalid_case", error=f"{type(exc).__name__}: {exc}")
            records.append(native(row))
            log.write(json.dumps(records[-1], allow_nan=False)+"\n")
            log.flush()
            save(args.out_dir, header, records)
            print(len(records), len(args.indices), row["case_id"], row["status"], row.get("failure_mode"),
                  "steps", row["steps"], row.get("error", ""), flush=True)
    if any(r["status"] == "invalid" for r in records):
        raise RuntimeError("Invalid measurements retained in summary.json")


def main():
    from isaaclab.app import AppLauncher
    from scripts.diagnostics.house_yaw_commands import plan

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("gt", "rgb", "contour"))
    parser.add_argument("--model-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--pilot-seed", type=int, default=SEED, choices=(SEED, *D_SEEDS))
    parser.add_argument("--indices", type=int, nargs="+", help="Default all 48 at 9317, D only for new seeds")
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if not args.enable_cameras:
        parser.error("Require --enable_cameras")
    try:
        args.indices = pilot_indices(args.pilot_seed, args.indices)
    except ValueError as exc:
        parser.error(str(exc))
    if args.out_dir.exists() and any(args.out_dir.iterdir()):
        parser.error("Specify an empty or new output directory")
    if replay.digest(args.model_dir/"model.npz") != FROZEN[4][0]:
        parser.error("Expected the frozen V4 checkpoint")
    model = student.VisualIL(args.model_dir, expected_version=4).model
    args.out_dir.mkdir(parents=True, exist_ok=True)
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success

        cfg = parse_env_cfg(paired.TASK, device=args.device, num_envs=1)
        cfg.seed = args.pilot_seed
        cfg.use_joint_position_actions()
        cfg.recorders = None
        cfg.terminations.success = cfg.terminations.time_out = None
        for name in (*replay.BLOCKS, "robot"):
            getattr(cfg.scene, name).spawn.activate_contact_sensors = True
        for name in evidence.CAMERAS:
            sensor = getattr(cfg.scene, name)
            sensor.update_latest_camera_pose = True
            # Required only by the unchanged reset diagnostic. No label enters plan().
            sensor.data_types = [*sensor.data_types, reset.INSTANCE]
            sensor.colorize_instance_id_segmentation = False
        env = gym.make(paired.TASK, cfg=cfg).unwrapped
        try:
            evaluate(env, args, startup, success, plan, model)
        finally:
            env.close()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
