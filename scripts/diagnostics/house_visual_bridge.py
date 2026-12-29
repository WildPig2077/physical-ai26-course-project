"""Twelve diagnostic rollouts for the first green-bridge image feature.

Invoke from the Advanced checkout. Only --run starts Isaac Sim. No training.
Without a mode, print the plan. --audit-dir rechecks saved data on CPU.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
import traceback

import numpy as np
from PIL import Image

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced import audit_house_visual_il as audit_il
from scripts.advanced import house_visual_il as student
from scripts.advanced import summarize_experiments as summary
from scripts.advanced import verify_house_visual_il as verifier
from scripts.advanced import eval_house_visual_il as ev
from scripts.advanced import house_assembly_evidence as evidence
from scripts.diagnostics import house_replay_data as replay

SCOPE = "bridge-green-feature-only-v2"
FROZEN_PROBE = "30dfdc24e0042706c030a968864d4619e6a7649b2730b1d1b0c1ec5871411bf7"
MOVES = {
    "in_dist_right": (0.055, 0.0),
    "gap_closure_left": (-0.055, 0.0),
    "diagonal_combo": (0.0, 0.055),
    "out_of_bounds": (0.0, -0.055),
}
MODES = ("original", "moved", "fixed_green")


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(4 * 1024**2), b""):
            h.update(part)
    return h.hexdigest()


def load_v2(directory):
    actor = student.VisualIL(directory, expected_version=2)
    require(actor.model["events"].tolist() == [215, 640] and len(actor.model["grip"]) == 775, "V2 timing")
    return actor


def plan():
    cases, split = evidence.read_cases(ev.DEV)
    rows = []
    for category, move in MOVES.items():
        case = next(c for c in cases if c["category"] == category)
        parent_id = case["case_id"]
        require(parent_id == f"dev_{category}_00", "Unexpected first development case")
        for mode in MODES:
            shift = np.array(move) if mode != "original" else np.zeros(2)
            xy = (np.asarray(case["green_xy"]) + shift).round(6)
            delta = (np.asarray(case["red_xy"]) - xy).round(6)
            require(np.linalg.norm(delta) > 0.10, "Unsafe initial object spacing")
            rows.append(
                dict(
                    **{
                        **case,
                        "green_xy": xy.tolist(),
                        "delta_xy": delta.tolist(),
                        "case_id": f"diagnostic_{parent_id}_{mode}",
                    },
                    episode=len(rows),
                    source_case_id=parent_id,
                    condition=mode,
                    case_seed=evidence.case_seed(split["seed"], parent_id),
                    shift_m=shift.tolist(),
                    rankable=False,
                )
            )
    return dict(
        scope=SCOPE,
        rankable=False,
        training=False,
        official_denominator=0,
        seed=split["seed"],
        source_dev_lf_sha256=split["cases_lf_sha256"],
        cases=rows,
    )


class FeatureIntervention:
    """Use the original actor except for the frozen two-component green feature."""

    def __init__(self, actor, frozen=None):
        self.actor = actor
        self.frozen = None if frozen is None else np.asarray(frozen, dtype=float).copy()
        self.reset()

    def reset(self):
        self.actor.reset()
        self.raw = self.uv = None

    def predict(self, front, wrist, q):
        if self.raw is None:
            self.raw = student.features(front)
            if self.frozen is not None:
                require(self.frozen.shape == (2,) and np.isfinite(self.frozen).all(), "Invalid green feature")
                # Assign only the green centroid. Red and the measured start remain live.
                uv = self.raw.copy()
                uv[0] = self.frozen
                self.actor.uv = uv
                self.actor.commands = student.trajectory(uv, np.asarray(q, dtype=float), self.actor.model)
        result = self.actor.predict(front, wrist, q)
        self.uv = self.actor.uv.copy()
        return result


class MeasuredTCP:
    """Capture the exact end_effector sensor used by the scoring predicate."""

    def __init__(self, contacts, env):
        self.contacts, self.env = contacts, env
        self.xyz = []

    def sample(self):
        forces = self.contacts.sample()
        data = self.env.scene["ee_frame"].data
        names = data.target_frame_names
        require(names.count("end_effector") == 1, "Unknown TCP order")
        self.xyz.append(
            (data.target_pos_w[0, names.index("end_effector")] - self.env.scene.env_origins[0]).clone()
        )
        return forces


def run(env, args, probe, actor, startup, success):
    import torch
    from simulator.utils.rollout_log import RolloutLogWriter

    root = args.out_dir
    rows = probe["cases"]
    env.reset(seed=probe["seed"])
    contacts = ev.diagnostic.Contacts(env)
    split = dict(
        cases_file="bridge_cases.json",
        cases_sha256=digest(root / "bridge_cases.json"),
        split_count=len(rows),
        seed=probe["seed"],
        split_task_id=SCOPE,
    )
    header = ev._header(env, args, split, actor, contacts, startup, success)
    require(
        header["step_dt_s"] == header["physics_dt_s"] == 1 / 60
        and header["actual_aa"] == 2
        and header["requested_aa"] == "FXAA"
        and header["decimation"] == header["render_interval"] == 1
        and header["camera_period_s"] == {k: 1 / 30 for k in ev.CAMERAS}
        and header["settle_steps"] == 30
        and success.MIN_FINGER_OPEN_SUM_M == 0.065,
        "Wrong recording conditions",
    )
    header.update(
        diagnostic=SCOPE,
        rankable=False,
        official_denominator=0,
        training=False,
        diagnostic_sha256=digest(Path(__file__)),
        source_dev_lf_sha256=probe["source_dev_lf_sha256"],
        case_seed_rule="case_seed(split_seed, source_case_id) for all three independent resets",
        comparison_limit="Separate diagnostic. Four source cases with two interventions each.",
        tcp_source="ee_frame.target_pos_w[end_effector] minus env origin",
        red_center_in_root=success.RED_CENTER_IN_ROOT,
        green_center_in_root=success.GREEN_CENTER_IN_ROOT,
        red_half_height_m=success.RED_HALF_HEIGHT_M,
        prediction_tcp_offset_m=0.1034,
        model_version=2,
    )
    writer = RolloutLogWriter(args.rollout_log, header)
    results = []
    start_time = time.perf_counter()
    bases = {}
    try:
        for params in rows:
            row = dict(**params, status="invalid", succeeded=None, failure_mode=None, start=None)
            i, parent, condition = row["episode"], row["source_case_id"], row["condition"]
            frozen = bases[parent] if condition == "fixed_green" else None
            policy = FeatureIntervention(actor, frozen)
            sensor = MeasuredTCP(contacts, env)
            try:
                # _run performs a fresh seeded reset, five home commands and one
                # camera refresh on *every* invocation, including fixed_green.
                ev._run(env, args, row, policy, None, sensor, startup, success)
                require(row["steps"] >= 641 and policy.raw is not None, "Incomplete diagnostic trial")
                if condition == "original":
                    bases[parent] = policy.raw[0].copy()
                row.update(
                    measured_uv=policy.raw.tolist(),
                    used_uv=policy.uv.tolist(),
                    fixed_green_uv=None if frozen is None else frozen.tolist(),
                )
                require(np.array_equal(policy.raw[1], policy.uv[1]), "Red feature was altered")
                xyz = torch.stack(sensor.xyz).detach().cpu().numpy()
                require(xyz.shape == (5 + 1 + row["steps"], 3) and np.isfinite(xyz).all(), "TCP trace gap")
                side = root / f"ep{i:03d}_tcp.npz"
                np.savez_compressed(
                    side,
                    warmup_tcp_m=xyz[:5],
                    tcp_m=xyz[5:],
                    planned_actions=actor.commands,
                    measured_uv=policy.raw,
                    used_uv=policy.uv,
                    case_id=row["case_id"],
                )
                row.update(
                    tcp_file=side.name, tcp_sha256=digest(side), rgb_archive_sha256=digest(root / row["rgb_file"])
                )
            except Exception as exc:
                row.update(status="invalid", succeeded=None, error=f"{type(exc).__name__}: {exc}")
                raise
            finally:
                s = row["start"]
                factors = (
                    dict(object_position=s["object_position"], lighting={"rect_light": s["lighting"]})
                    if s
                    else {}
                )
                writer.write_episode(
                    i,
                    "aborted" if row["status"] == "invalid" else row["status"],
                    factors,
                    instruction=s["instruction"] if s else None,
                )
                writer.flush()
                results.append(row)
                progress = dict(
                    **header,
                    episodes=results,
                    planned_ids=[r["case_id"] for r in rows],
                    elapsed_s=time.perf_counter() - start_time,
                    diagnostic_complete=len(results) == 12 and all(r["status"] != "invalid" for r in results),
                )
                replay.write_json(root / "bridge_summary.json", progress)
                print(
                    f"{i + 1}/12 {row['case_id']} {row['status']} "
                    f"steps={row.get('steps')} support={row.get('last_terminal_support_steps')} "
                    f"wall={row.get('action_wall_steps')} open={row.get('events', {}).get('first_open_after_close')}",
                    flush=True,
                )
    finally:
        writer.close()


def rotate(q, v):
    q = np.asarray(q, float)
    q = q / np.linalg.norm(q, axis=-1, keepdims=True)
    u = q[..., 1:]
    return v + 2 * np.cross(u, np.cross(u, v) + q[..., :1] * v)


def check_reset(base, live, fixed):
    """Hold reset and arm/camera conditions fixed. Allow measured image noise."""
    ref, moved, frozen = (r["start"] for r in (base, live, fixed))
    require(moved["reset"] == frozen["reset"], "Intervention changed the physical reset")
    for s in (moved, frozen):
        for key in ("robot_base", "seed", "lighting", "light_color_rgb", "instruction", "warmup_action"):
            require(ref[key] == s[key], f"Changed setup {key}")
        for key in ("joint_pos", "joint_vel", "object_quat_wxyz", "object_lin_vel", "object_ang_vel"):
            require(ref["reset"][key] == s["reset"][key], f"Changed reset {key}")
        for name in replay.BLOCKS:
            shift = np.array(s["reset"]["object_position"][name]) - ref["reset"]["object_position"][name]
            intended = [*live["shift_m"], 0.0] if name == "green_block" else np.zeros(3)
            require(np.allclose(shift, intended, atol=2e-6, rtol=0), "Uncontrolled object position")
        require(np.allclose(s["joint_pos"], ref["joint_pos"], atol=1e-5, rtol=0), "Changed home")
        for name in ev.CAMERAS:
            for key in ("pos_m", "quat_wxyz", "intrinsics"):
                require(
                    np.allclose(s["cameras"][name][key], ref["cameras"][name][key], atol=1e-5, rtol=0),
                    "Changed camera",
                )


def check_commands(actor, row, image, d, trace, green):
    raw = student.features(image)
    measured = np.asarray(row["measured_uv"])
    require(measured.shape == (2, 2) and np.allclose(measured, raw, atol=1e-8, rtol=0), "Changed initial UV")
    used = measured.copy()
    if row["condition"] == "fixed_green":
        require(green is not None and np.array_equal(row["fixed_green_uv"], green), "Wrong original green")
        used[0] = green
    else:
        require(row["fixed_green_uv"] is None, "Unexpected frozen input")
    require(
        np.array_equal(d["measured_uv"], measured)
        and np.array_equal(row["used_uv"], used)
        and np.array_equal(d["used_uv"], used)
        and np.array_equal(row["detected_uv"], used),
        "Changed red or green feature",
    )
    commands = d["planned_actions"]
    rebuilt = student.trajectory(used, trace["joint_pos"][0].astype(float), actor.model)
    require(
        commands.shape == (775, 8) and np.max(np.abs(rebuilt - commands)) <= 3e-6,
        "Initial observation does not reproduce commands",
    )
    require(
        np.array_equal(trace["action"], commands[np.minimum(np.arange(row["steps"]), 774)]),
        "Executed actions differ from the plan",
    )


def measure(root, s, row, actor, green, trace_only):
    i = row["episode"]
    side = root / f"ep{i:03d}_tcp.npz"
    require(side.name == row["tcp_file"] and digest(side) == row["tcp_sha256"], "TCP digest")
    with np.load(side, allow_pickle=False) as a, np.load(root / row["trace_file"], allow_pickle=False) as b:
        d, t = dict(a), dict(b)
    n = row["steps"]
    require(
        d["case_id"].item() == row["case_id"]
        and d["warmup_tcp_m"].shape == (5, 3)
        and np.isfinite(d["warmup_tcp_m"]).all(),
        "Wrong TCP case or warmup",
    )
    require(
        t["contact_order"].tolist() == list(replay.CONTACTS) and t["contacts"].shape == (n + 1, 7),
        "Force channels",
    )
    metrics = ev.contact_report(t["contacts"], t["warmup_contacts"], row["succeeded"])
    require(all(row[k] == v for k, v in metrics.items()), "Inconsistent contact summary")
    require(
        np.array_equal(t["policy_call_step"], np.arange(n))
        and row["visual_inferences"] == 1
        and np.array_equal(t["visual_inference_step"], [0]),
        "Wrong vision schedule",
    )
    require(row["rgb_file"] == f"ep{i:03d}_rgb.npz", "RGB name")
    with Image.open(root / f"ep{i:03d}_start_front.png") as im:
        check_commands(actor, row, np.asarray(im), d, t, green)
    count = 0
    require(np.array_equal(t["camera_frames"], np.tile((t["step"] // 2 + 1)[:, None], (1, 2))), "Camera clock")
    if not trace_only:
        require(digest(root / row["rgb_file"]) == row["rgb_archive_sha256"], "RGB digest")
        count = audit_il.verify_rgb(root, row, t["camera_frames"])
    # Use the same sensor as the scorer. Command FK provides a separate prediction.
    tcp = d["tcp_m"].astype(float)
    center = {
        k: t[k + "_position"] + rotate(t[k + "_quat_wxyz"], np.asarray(s[k + "_center_in_root"]))
        for k in ("red", "green")
    }
    require(
        tcp.shape == (n + 1, 3)
        and np.isfinite(tcp).all()
        and np.max(abs(tcp[:, 2] - center["red"][:, 2] - s["red_half_height_m"] - t["tcp_clearance_m"])) < 1e-5,
        "Wrong TCP convention",
    )
    base = row["start"]["robot_base"]
    xyz, angles = student.forward(t["action"][[640], :7])
    predicted = base["pos"] + rotate(base["rot"], xyz[0] + 0.1034 * angles[0, :, 2])
    opened = row["events"]["first_open_after_close"]

    def xy(a):
        return a[opened, :2].tolist() if opened is not None else None

    return dict(
        condition=row["condition"],
        case_id=row["case_id"],
        frames_verified=count,
        succeeded=row["succeeded"],
        open_step=opened,
        predicted_xy_m=predicted[:2].tolist(),
        tcp_xy_m=xy(tcp),
        red_xy_m=xy(center["red"]),
        green_xy_m=xy(center["green"]),
        terminal_planar_mm=row["planar_error_mm"],
        **metrics,
    )


def project_mm(reference, trial, direction):
    if trial is None or reference is None:
        return None
    direction = np.asarray(direction, float)
    return float(1000 * (np.asarray(trial) - reference) @ direction / np.linalg.norm(direction))


def audit(root, model_dir, trace_only=False):
    actor = load_v2(model_dir)
    s = json.loads((root / "bridge_summary.json").read_bytes())
    probe = plan()
    cases = probe["cases"]
    require(
        json.loads((root / "bridge_cases.json").read_bytes()) == probe
        and s["cases_sha256"] == digest(root / "bridge_cases.json"),
        "Diagnostic plan",
    )
    require(
        s["diagnostic"] == SCOPE
        and s["diagnostic_complete"]
        and s["model_version"] == 2
        and s["split_count"] == 12
        and not s["training"]
        and not s["rankable"]
        and s["official_denominator"] == 0
        and s["source_dev_lf_sha256"] == probe["source_dev_lf_sha256"]
        and s["seed"] == s["scene_seed"] == probe["seed"]
        and s["planned_ids"] == [c["case_id"] for c in cases],
        "Diagnostic identity or coverage",
    )
    require(s["diagnostic_sha256"] in (FROZEN_PROBE, digest(Path(__file__))), "Unknown probe")
    verifier.verify_reference(s, 2, digest(model_dir / "model.npz"))
    require(
        s["policy"] == "vision"
        and s["task"] == ev.paired.TASK
        and s["num_envs"] == 1
        and s["actual_aa"] == 2
        and s["requested_aa"] == "FXAA"
        and s["settle_steps"] == 30
        and s["step_dt_s"] == s["physics_dt_s"] == 1 / 60
        and s["episode_length_s"] == 20
        and s["decimation"] == s["render_interval"] == s["num_start_renders"] == s["action_horizon"] == 1
        and s["camera_period_s"] == {k: 1 / 30 for k in ev.CAMERAS}
        and s["prediction_tcp_offset_m"] == 0.1034
        and s["green_center_in_root"] == [0.015462, 0.005959, 0.001876]
        and s["red_center_in_root"] == [-0.019756, 0.004291, 0.000128]
        and s["red_half_height_m"] == 0.017678,
        "Wrong protocol",
    )
    settings = {k: s[k] for k in summary.PROTOCOL_KEYS}
    require(
        s["protocol_sha256"] == evidence.fingerprint({"settings": settings, "source": s["source_sha256"]})
        and s["eval_sha256"] == s["source_sha256"]["eval_house_visual_il.py"],
        "Protocol digest",
    )
    logs = [json.loads(line) for line in (root / "bridge_rollout.jsonl").read_bytes().splitlines()]
    require(
        len(logs) == 13
        and logs[0]["type"] == "header"
        and all(s[k] == v for k, v in logs[0].items() if k not in ("type", "version")),
        "Diagnostic header",
    )
    rows = s["episodes"]
    records = []
    for i, (row, case, log) in enumerate(zip(rows, cases, logs[1:], strict=True)):
        require(
            all(row[k] == v for k, v in case.items()) and type(row["succeeded"]) is bool and row["steps"] >= 641,
            "Missing outcome or changed case",
        )
        # Case seed uses the original ID. The trace itself has a unique diagnostic ID.
        summary._check_episode(root, s, row, dict(case, case_id=case["source_case_id"]))
        start = row["start"]
        require(
            log["type"] == "episode"
            and log["episode"] == i
            and log["status"] == row["status"]
            and log["instruction"] == start["instruction"]
            and log["factors"]["object_position"] == start["object_position"]
            and log["factors"]["lighting"]["rect_light"] == start["lighting"],
            "Rollout log",
        )
        if i % 3 == 0:
            check_reset(*rows[i : i + 3])
        green = rows[i - 2]["measured_uv"][0] if i % 3 == 2 else None
        rec = measure(root, s, row, actor, green, trace_only)
        if i % 3:
            ref = records[i - i % 3]
            rec["along_shift_mm"] = {
                k.removesuffix("_xy_m"): project_mm(ref[k], rec[k], case["shift_m"])
                for k in ("predicted_xy_m", "tcp_xy_m", "red_xy_m", "green_xy_m")
            }
        records.append(rec)
    counts = {}
    for condition in MODES:
        group = [r for r in records if r["condition"] == condition]
        counts[condition] = dict(
            n=len(group),
            succeeded=sum(r["succeeded"] for r in group),
            supported_success=sum(r["verified_physical_end"] for r in group),
            wall_cases=sum(max(r["peak_wall_N"], r["warmup_wall_peak_N"]) > 0 for r in group),
        )
        if condition != "original":
            medians = {}
            for key in ("predicted", "tcp", "red", "green"):
                values = [r["along_shift_mm"][key] for r in group]
                medians[key] = None if None in values else float(np.median(values))
            counts[condition]["median_along_shift_mm"] = medians
    return dict(
        scope=SCOPE,
        training=False,
        rankable=False,
        official_denominator=0,
        model_sha256=s["model_sha256"],
        summary_sha256=digest(root / "bridge_summary.json"),
        all_rgb_inspected=not trace_only,
        frames_verified=sum(r["frames_verified"] for r in records),
        counts=counts,
        episodes=records,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--run", action="store_true", help="Launch the diagnostic in Isaac Sim")
    group.add_argument("--audit-dir", type=Path, help="Verify an existing diagnostic directory")
    p.add_argument("--model-dir", type=Path)
    p.add_argument("--trace-only", action="store_true", help="Do not require or attest the large RGB archives")
    p.add_argument("--report", type=Path)
    p.add_argument("--out-dir", type=Path)
    if "--run" in sys.argv:
        from isaaclab.app import AppLauncher

        AppLauncher.add_app_launcher_args(p)
    args = p.parse_args()
    if (args.report or args.trace_only) and not args.audit_dir:
        p.error("--report and --trace-only require --audit-dir")
    if args.out_dir and not args.run:
        p.error("--out-dir requires --run")
    probe = plan()
    if not args.run and not args.audit_dir:
        print(json.dumps(probe, indent=2))
        return
    if not args.model_dir:
        p.error("Supply --model-dir for execution or verification")
    if args.audit_dir:
        result = audit(args.audit_dir, args.model_dir, args.trace_only)
        text = json.dumps(result, indent=2, allow_nan=False)
        if args.report:
            with args.report.open("x", encoding="utf8") as f:
                f.write(text + "\n")
        print(text)
        return
    actor = load_v2(args.model_dir)
    require(args.enable_cameras and args.out_dir is not None, "Supply --enable_cameras and --out-dir")
    args.out_dir = args.out_dir.resolve()
    args.out_dir.mkdir(parents=True, exist_ok=False)
    require(shutil.disk_usage(args.out_dir).free >= 14_000_000_000, "Allow at least 14 GB for complete RGB")
    args.policy = "vision"
    args.action_horizon = 1
    args.episode_length_s = 20.0
    args.rollout_log = args.out_dir / "bridge_rollout.jsonl"
    replay.write_json(args.out_dir / "bridge_cases.json", probe)
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success

        cfg = parse_env_cfg(ev.paired.TASK, device=args.device, num_envs=1)
        cfg.seed = probe["seed"]
        cfg.use_joint_position_actions()
        cfg.recorders = None
        cfg.terminations.success = cfg.terminations.time_out = None
        for name in (*replay.BLOCKS, "robot"):
            getattr(cfg.scene, name).spawn.activate_contact_sensors = True
        for name in ev.CAMERAS:
            getattr(cfg.scene, name).update_latest_camera_pose = True
        env = gym.make(ev.paired.TASK, cfg=cfg).unwrapped
        try:
            run(env, args, probe, actor, startup, success)
        finally:
            env.close()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
