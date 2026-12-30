"""Development-only VisualIL and ACT rollouts with identical cameras and force probes.

Each RGB archive contains every new lossless frame. The trace maps observations
to camera frame numbers. Commands use the observation immediately before them.
Frame zero is the shared post-warmup state and is never scored for stability.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import sys
import time
import traceback
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

# ruff: noqa: E402 -- allow standalone launch from the scripts directory.
from scripts.advanced import eval_house_assembly_paired as paired
from scripts.advanced import house_assembly_evidence as evidence
from scripts.advanced.house_assembly_evidence import CAMERAS, InvalidCase
from scripts.diagnostics import house_replay_data as replay
from scripts.diagnostics import replay_house_assembly as diagnostic

DEV = ROOT / "docs/advanced-level/splits/dev_cases.json"
ACT_FILES = ("model/model.safetensors", "model/config.json", "stats.npz")


class RGBArchive:
    """Store each camera buffer once. Repeated observations reference its frame number."""

    def __init__(self, path):
        self.path = path
        self.last = {key: 0 for key in CAMERAS}
        self.frames = {}
        self.hashes = {key: hashlib.sha256() for key in CAMERAS}
        self.file = zipfile.ZipFile(path, "x", compression=zipfile.ZIP_STORED)

    def capture(self, scene):
        for name in CAMERAS:
            sensor = scene[name]
            number = int(sensor.frame[0])
            if number and number == self.last[name]:
                continue
            if number != self.last[name]+1:
                raise InvalidCase(f"{name} missing or discontinuous frame")
            rgb = paired._rgb(sensor)
            if rgb.shape != (480, 640, 3) or rgb.dtype != np.uint8:
                raise InvalidCase(f"Malformed {name} image")
            with self.file.open(f"{name}_{number:04d}.npy", "w") as dest:
                np.lib.format.write_array(dest, rgb, allow_pickle=False)
            self.hashes[name].update(rgb)
            self.frames[name] = rgb
            self.last[name] = number

    def metadata(self):
        return dict(rgb_file=self.path.name, unique_frames=self.last,
                    rgb_stream_sha256={k: h.hexdigest() for k, h in self.hashes.items()})


def contact_report(contacts, warmup, success):
    """Independent physical evidence. Exclude sample 0, already counted in warmup."""
    if (contacts.ndim != 2 or contacts.shape[1] != len(replay.CONTACTS) or warmup.shape != (5, 7)
            or not np.isfinite(contacts).all() or not np.isfinite(warmup).all()):
        raise InvalidCase("Incomplete contact trace")
    roof, table, floor, left, right, base, wall = contacts[1:].T
    supported = (roof > 0) & (table > 0) & (floor == 0) & (left == 0) & (right == 0) & (base == 0)
    return dict(
        warmup_wall_peak_N=float(warmup[:, -1].max()), peak_wall_N=float(wall.max(initial=0)),
        action_wall_steps=int((wall > 0).sum()), first_wall_step=replay.first(wall > 0),
        bilateral_steps=int(((left > 0) & (right > 0)).sum()),
        last_terminal_support_steps=int(supported[-30:].sum()),
        verified_physical_end=bool(success and len(supported) >= 30 and supported[-30:].all()),
        terminal_roof_load_N=float(np.median(roof[-30:])) if len(roof) else None,
        terminal_table_load_N=float(np.median(table[-30:])) if len(table) else None,
    )


def _header(env, args, split, policy, contacts, startup, success):
    import torch
    from simulator.utils.rollout_log import asset_pose

    cfg = env.cfg
    sources = [
        Path(__file__), Path(paired.__file__), Path(evidence.__file__), Path(evidence.t039.__file__),
        Path(startup.__file__), Path(success.__file__), Path(diagnostic.__file__), Path(replay.__file__),
        Path(inspect.getfile(type(cfg))), Path(inspect.getfile(type(cfg).__bases__[0])),
    ]
    files = ACT_FILES if args.policy == "act" else ("model.npz",)
    model = {f: replay.digest(args.model_dir / f) for f in files}
    hashes = {path.name: replay.digest(path) for path in sources}
    actor_source = Path(inspect.getfile(type(policy)))
    settings = dict(
        task=paired.TASK, num_envs=1, step_dt_s=float(env.step_dt), physics_dt_s=float(env.physics_dt),
        decimation=cfg.decimation, render_interval=cfg.sim.render_interval,
        requested_aa=cfg.sim.render.antialiasing_mode, actual_aa=env.sim.get_setting("/rtx/post/aa/op"),
        camera_period_s={k: env.scene[k].cfg.update_period for k in CAMERAS},
        num_start_renders=1, episode_length_s=20., settle_steps=success.DEFAULT_SETTLE_STEPS,
        device=str(env.device), torch_version=str(torch.__version__), control="joint_position",
        solver_type=cfg.sim.physx.solver_type, scene_seed=cfg.seed, runtime=paired._runtime(env.device),
    )
    return dict(
        **split, **settings, source_sha256=hashes, eval_file=str(sources[0]), eval_sha256=hashes[sources[0].name],
        protocol_sha256=evidence.fingerprint({"settings": settings, "source": hashes}),
        model_files_sha256=model, model_sha256=model[files[0]], checkpoint=str(args.model_dir / files[0]),
        policy=args.policy, policy_source_sha256={actor_source.name: replay.digest(actor_source)},
        action_horizon=args.action_horizon, robot_base=asset_pose(env.scene, "robot", 0), fixed_objects={},
        contact_order=replay.CONTACTS, contact_filters=contacts.filters, rankable=False,
        policy_inputs="front,wrist,q9 at each chunk" if args.policy == "act" else "front,q7 at step 0 only",
        policy_timing="One command per tick. Observe step i before executing command i+1.",
        comparison_limit="Development evidence only. Model and visual refresh schedule vary together.",
    )


def _run(env, args, row, policy, stats, contacts, startup, success):
    import torch
    from simulator.utils.rollout_log import asset_pose

    policy.reset()
    ep, seed = row["episode"], row["case_seed"]
    prefix = f"ep{ep:03d}"
    warm = []
    start = startup.reset_case(env, row, seed=seed, on_step=lambda e: warm.append(contacts.sample()[0].clone()))
    startup.refresh_first_observation(env)
    success.reset_stability_counter(env)
    start["robot_base"] = asset_pose(env.scene, "robot", 0)
    start["cameras"] = paired._first_frames(env, args.out_dir, ep)
    row.update(start=start, start_sha256=evidence.validate_start(start, row, seed))
    samples, commands, calls, looks = [], [], [], []
    reached = False
    rejected = None
    archive = RGBArchive(args.out_dir / f"{prefix}_rgb.npz")

    def observe(metrics):
        s = paired._sample(env, metrics)
        s["contacts"] = contacts.sample()[0].clone()
        samples.append(s)
        archive.capture(env.scene)

    with archive.file, torch.no_grad():
        observe(success.house_stack_metrics(env))
        for i in range(1200):
            pointer = i % args.action_horizon
            if args.policy == "vision":
                calls.append(i)
                if i == 0:
                    looks.append(i)
                # Only copied sensor readings cross the VisualIL interface.
                q = samples[-1]["joint_pos"].cpu().numpy().copy()
                command = np.asarray(policy.predict(archive.frames["front"], archive.frames["wrist"], q), np.float32)
                if command.shape != (8,):
                    raise InvalidCase("Vision policy returned an incompatible action shape")
                act = torch.tensor(command, device=env.device).unsqueeze(0)
                if i == 0 and getattr(policy, "uv", None) is not None:
                    row["detected_uv"] = np.asarray(policy.uv).tolist()
            else:
                if pointer == 0:
                    calls.append(i)
                    looks.append(i)
                    chunk = paired._infer(policy, stats, env)
                act = chunk[:, pointer]
            if not bool(torch.isfinite(act).all()):
                rejected = (~torch.isfinite(act[0])).cpu().numpy()
                break
            commands.append(act[0].clone())
            _, _, done, timeout, _ = env.step(act)
            if bool(done[0]) or bool(timeout[0]):
                raise InvalidCase("Automatic reset during evaluation")
            reached = bool(success.update_house_stability(env, settle_steps=30)[0])
            if bool(env._house_assembly_measurement_invalid[0]):
                raise InvalidCase("Incomplete stability measurement")
            observe(env._house_assembly_metrics)
            if reached:
                break

    trace = paired._trace(samples, commands)
    trace.update(warmup_contacts=torch.stack(warm).cpu().numpy(), policy_call_step=np.array(calls),
                 visual_inference_step=np.array(looks))
    row.update(**archive.metadata(), **contact_report(trace["contacts"], trace["warmup_contacts"], reached))
    events, failure = evidence.events(trace, success.MIN_FINGER_OPEN_SUM_M, reached)
    reason = "sustained_stack" if reached else "timeout"
    if rejected is not None:
        trace["rejected_nonfinite"] = rejected
        row.update(rejected_command_step=len(commands)+1, rejected_channels=np.flatnonzero(rejected).tolist())
        reason = failure = "invalid_policy_action"
    trace_path = args.out_dir / f"{prefix}.npz"
    np.savez_compressed(trace_path, **trace, case_id=row["case_id"], step_dt_s=env.step_dt,
                        camera_order=CAMERAS, case_seed=seed, contact_order=replay.CONTACTS)
    for name in CAMERAS:
        Image.fromarray(archive.frames[name]).save(args.out_dir / f"{prefix}_end_{name}.png")
    row.update(
        trace_file=trace_path.name, trace_sha256=replay.digest(trace_path), steps=len(commands), inferences=len(calls),
        visual_inferences=len(looks), events=events, failure_mode=failure, termination_reason=reason,
        first_success_step=len(commands) if reached else None, total_sim_time_s=(5+len(commands))*env.step_dt,
        **{k+"m": float(trace[k][-1]*1000)
           for k in ("span_offset_m", "thick_offset_m", "planar_error_m", "up_offset_m", "support_gap_m")},
        **{k: float(trace[k][-1]) for k in ("green_tilt_deg", "red_tilt_deg", "yaw_align_deg")},
        **evidence.score_trace(trace, env.step_dt, reached),
    )
    row.update(status="succeeded" if reached else "failed", succeeded=reached)


def evaluate(env, args, cases, split, startup, success):
    from simulator.utils.rollout_log import RolloutLogWriter

    if args.policy == "vision":
        from scripts.advanced.house_visual_il import VisualIL

        policy, stats = VisualIL(args.model_dir), None
    else:
        policy, stats = paired._load_policy(args.model_dir, args.device)
        if not 1 <= args.action_horizon <= policy.config.chunk_size:
            raise ValueError("Invalid ACT horizon")
    if env.cfg.decimation != 1 or env.physics_dt != env.step_dt or not np.isclose(env.step_dt, 1/60):
        raise ValueError("Expected 60 Hz physics and control")
    env.reset(seed=split["seed"])
    contacts = diagnostic.Contacts(env)
    header = _header(env, args, split, policy, contacts, startup, success)
    writer = RolloutLogWriter(args.rollout_log, header)
    records = []
    started = time.perf_counter()
    try:
        for i, case in enumerate(cases):
            row = dict(**case, episode=i, case_seed=evidence.case_seed(split["seed"], case["case_id"]),
                       status="invalid", succeeded=None, failure_mode=None, start=None)
            try:
                _run(env, args, row, policy, stats, contacts, startup, success)
            except InvalidCase as exc:
                row["termination_reason"] = str(exc)
            except Exception as exc:
                row["termination_reason"] = f"{type(exc).__name__}: {exc}"
                raise
            finally:
                start = row["start"]
                factors = {"object_position": start["object_position"],
                           "lighting": {"rect_light": start["lighting"]}} if start else {}
                writer.write_episode(i, "aborted" if row["status"] == "invalid" else row["status"], factors,
                                     instruction=start["instruction"] if start else None)
                writer.flush()
                records.append(row)
                summary = paired._save_summary(args, header, cases, records, time.perf_counter()-started)
                print(f"[{i+1}/{len(cases)}] {case['case_id']} {row['status']} {row['termination_reason']} "
                      f"wall={row.get('action_wall_steps')} support={row.get('last_terminal_support_steps')}", flush=True)
        if summary["invalid_cases"]:
            raise RuntimeError("Incomplete physical evidence, inspect summary.json")
    finally:
        writer.close()


def main():
    from isaaclab.app import AppLauncher

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", required=True, choices=("vision", "act"))
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--cases", type=Path, default=DEV, help="Case split JSON (defaults to dev_cases.json).")
    parser.add_argument("--action-horizon", type=int)
    parser.add_argument("--max-cases", type=int, default=0, help="Positive limits are diagnostic only.")
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if not args.enable_cameras or args.max_cases < 0:
        parser.error("Require --enable_cameras and nonnegative --max-cases")
    args.episode_length_s = 20.
    if args.action_horizon is None:
        args.action_horizon = 1 if args.policy == "vision" else 20
    if args.policy == "vision" and args.action_horizon != 1:
        parser.error("VisualIL retrieves one command per predict()")
    args.rollout_log = args.out_dir / "rollout.jsonl"
    if args.out_dir.exists() and any(args.out_dir.iterdir()):
        parser.error("Specify an empty output path to preserve previous evidence")
    cases, split = evidence.read_cases(args.cases)
    cases = cases[:args.max_cases or None]
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success

        args.out_dir.mkdir(parents=True, exist_ok=True)
        cfg = parse_env_cfg(paired.TASK, device=args.device, num_envs=1)
        cfg.seed = split["seed"]
        cfg.use_joint_position_actions()
        cfg.recorders = None
        cfg.terminations.success = cfg.terminations.time_out = None
        for name in (*replay.BLOCKS, "robot"):
            getattr(cfg.scene, name).spawn.activate_contact_sensors = True
        for name in CAMERAS:
            getattr(cfg.scene, name).update_latest_camera_pose = True
        env = gym.make(paired.TASK, cfg=cfg).unwrapped
        try:
            evaluate(env, args, cases, split, startup, success)
        finally:
            env.close()
    except Exception:
        # Kit can terminate the process before Python replays this traceback.
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
