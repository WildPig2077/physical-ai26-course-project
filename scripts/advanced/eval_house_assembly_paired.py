"""ACT evaluation on fixed House Assembly cases with measured reset and T039 evidence.

The environment is the registered House Assembly task. The separate random
evaluation file is not loaded. A fixed case supplies scene factors only.
"""

from __future__ import annotations

import argparse
import inspect
import json
import math
import platform
import sys
import time
from importlib import metadata
from pathlib import Path

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced import house_assembly_evidence as evidence
from scripts.advanced.house_assembly_evidence import CAMERAS, InvalidCase

TASK = "HCIS-HouseAssembly-SingleArm-v0"
SCALARS = (
    "span_offset_m", "thick_offset_m", "planar_error_m", "up_offset_m", "green_tilt_deg",
    "red_tilt_deg", "yaw_align_deg", "finger_open_sum_m", "tcp_clearance_m",
    "support_gap_m", "lowest_gap_m", "red_speed_m_s", "green_speed_m_s",
)


def _load_policy(model_dir: Path, device: str):
    import draccus
    import torch
    from lerobot.policies.act.configuration_act import ACTConfig
    from lerobot.policies.act.modeling_act import ACTPolicy
    from safetensors.torch import load_file

    raw = json.loads((model_dir / "model/config.json").read_bytes())
    if raw.pop("type") != "act" or raw.get("temporal_ensemble_coeff") is not None:
        raise ValueError("This evaluator requires a non-ensembled ACT checkpoint")
    # Decode the saved architecture and input channel order, without fetching backbone weights.
    raw.update(device=device, pretrained_backbone_weights=None, push_to_hub=False)
    cfg = draccus.decode(ACTConfig, raw)
    expected = {"observation.state": (9,), **{f"observation.images.{k}": (3, 240, 320) for k in CAMERAS}}
    if {k: tuple(v.shape) for k, v in cfg.input_features.items()} != expected or tuple(cfg.output_features["action"].shape) != (8,):
        raise ValueError("Expected two 240x320 cameras, nine joint states and eight actions")
    policy = ACTPolicy(cfg).to(device).eval()
    policy.load_state_dict(load_file(str(model_dir / "model/model.safetensors")), strict=True)
    stats = {}
    with np.load(model_dir / "stats.npz", allow_pickle=False) as archive:
        for key, n in (("mean", 9), ("std", 9), ("a_mean", 8), ("a_std", 8)):
            a = archive[key]
            if a.shape != (n,) or not np.isfinite(a).all() or (key.endswith("std") and (a <= 0).any()):
                raise ValueError(f"Invalid normalization {key}")
            stats[key] = torch.as_tensor(a, device=device, dtype=torch.float32)
    stats["rgb_mean"] = torch.tensor([0.485, 0.456, 0.406], device=device).view(1, 3, 1, 1)
    stats["rgb_std"] = torch.tensor([0.229, 0.224, 0.225], device=device).view(1, 3, 1, 1)
    return policy, stats


def _infer(policy, stats, env):
    import torch
    import torch.nn.functional as F

    # Never expose the fixed case, seed, object poses, or success metadata to ACT.
    q = env.scene["robot"].data.joint_pos[:, :9]
    obs = {"observation.state": (q - stats["mean"]) / stats["std"]}
    for name in CAMERAS:
        rgb = env.scene[name].data.output["rgb"][..., :3].permute(0, 3, 1, 2).float()
        resized = F.interpolate(rgb, size=(240, 320), mode="bilinear", align_corners=False)
        # Match the training script's quantized resized RGB cache.
        obs[f"observation.images.{name}"] = (resized.round()/255 - stats["rgb_mean"]) / stats["rgb_std"]
    with torch.autocast("cuda", dtype=torch.bfloat16, enabled=q.is_cuda):
        chunk = policy.predict_action_chunk(obs).float()
    if tuple(chunk.shape) != (1, policy.config.chunk_size, 8):
        raise ValueError("Unexpected ACT chunk shape")
    return chunk * stats["a_std"] + stats["a_mean"]


def _rgb(camera):
    return camera.data.output["rgb"][0, :, :, :3].detach().cpu().numpy().copy()


def _first_frames(env, out_dir: Path, episode: int):
    from PIL import Image

    info = {}
    for name in CAMERAS:
        camera = env.scene[name]
        data = camera.data
        rgb = _rgb(camera)
        if rgb.dtype != np.uint8 or rgb.shape != (480, 640, 3) or rgb.max() == rgb.min():
            raise InvalidCase(f"{name} invalid first RGB")
        info[name] = dict(
            shape=list(rgb.shape), frame=int(camera.frame[0]), update_period_s=camera.cfg.update_period,
            pos_m=(data.pos_w[0] - env.scene.env_origins[0]).tolist(),
            quat_wxyz=data.quat_w_world[0].tolist(), intrinsics=data.intrinsic_matrices[0].tolist(),
            rgb_sha256=evidence.sha256(rgb.tobytes()),
        )
        Image.fromarray(rgb).save(out_dir / f"ep{episode:03d}_start_{name}.png")
    return info


def _sample(env, metrics):
    """Copy mutable simulation buffers before the next physics step."""
    import torch

    if not bool(metrics["measurement_valid"][0]):
        raise InvalidCase("Unavailable pose, joint, TCP or support measurement")
    robot = env.scene["robot"].data
    return dict(
        joint_pos=robot.joint_pos[0, :9].clone(), joint_vel=robot.joint_vel[0, :9].clone(),
        green_position=env.scene["green_block"].data.root_pos_w[0] - env.scene.env_origins[0],
        red_position=env.scene["red_block"].data.root_pos_w[0] - env.scene.env_origins[0],
        green_quat_wxyz=env.scene["green_block"].data.root_quat_w[0].clone(),
        red_quat_wxyz=env.scene["red_block"].data.root_quat_w[0].clone(),
        camera_frames=torch.stack([env.scene[k].frame[0] for k in CAMERAS]),
        metrics=torch.stack([metrics[k][0] for k in SCALARS]),
        episode_step=env.episode_length_buf[0].clone(),
    )


def _trace(samples, commands):
    import torch

    data = {k: torch.stack([s[k] for s in samples]).cpu().numpy() for k in samples[0]}
    data.update(zip(SCALARS, data.pop("metrics").T))
    data["step"] = data["episode_step"] - data["episode_step"][0]
    data["action"] = torch.stack(commands).cpu().numpy() if commands else np.empty((0, 8), np.float32)
    for key, arr in data.items():
        if not np.isfinite(arr).all():
            raise InvalidCase(f"Non-finite {key}")
    return data


def _run_case(env, policy, stats, case, rec, args, max_steps, startup, success):
    import torch
    from PIL import Image
    from simulator.utils.rollout_log import asset_pose

    ep, seed = rec["episode"], rec["case_seed"]
    policy.reset()
    try:
        start = startup.reset_case(env, case, seed=seed)
        startup.refresh_first_observation(env)
    except (RuntimeError, ValueError) as exc:
        raise InvalidCase(f"Reset failed: {exc}") from exc
    success.reset_stability_counter(env)
    start["robot_base"] = asset_pose(env.scene, "robot", 0)
    start["cameras"] = _first_frames(env, args.out_dir, ep)
    rec["start_sha256"] = evidence.validate_start(start, case, seed)
    rec["start"] = start
    samples = [_sample(env, success.house_stack_metrics(env))]
    commands = []
    chunk = None
    n_inferences = 0
    succeeded = False
    rejected = None
    with torch.no_grad():
        for t in range(max_steps):
            pointer = t % args.action_horizon
            if not pointer:
                chunk = _infer(policy, stats, env)
                n_inferences += 1
            act = chunk[:, pointer]
            if not bool(torch.isfinite(act).all()):
                # Do not apply a malformed command. Save the executed prefix,
                # including its endpoint, even when the first output is bad.
                rejected = (~torch.isfinite(act[0])).cpu().numpy()
                break
            commands.append(act[0].clone())
            _, _, terminated, truncated, _ = env.step(act)
            if bool(terminated[0]) or bool(truncated[0]):
                raise InvalidCase("Unexpected environment reset during evaluation")
            reached = success.update_house_stability(env, settle_steps=success.DEFAULT_SETTLE_STEPS)
            if bool(env._house_assembly_measurement_invalid[0]):
                raise InvalidCase("Incomplete success evidence")
            samples.append(_sample(env, env._house_assembly_metrics))
            if bool(reached[0]):
                succeeded = True
                break

    trace = _trace(samples, commands)
    if rejected is not None:
        trace["rejected_nonfinite"] = rejected
        rec.update(rejected_command_step=len(commands)+1, rejected_channels=np.flatnonzero(rejected).tolist())
    dt = float(env.step_dt)
    trace_path = args.out_dir / f"ep{ep:03d}.npz"
    np.savez_compressed(trace_path, **trace, case_id=case["case_id"], step_dt_s=dt,
                        camera_order=CAMERAS, case_seed=seed)
    rec.update(trace_file=trace_path.name, trace_sha256=evidence.sha256(trace_path.read_bytes()))
    rec.update(evidence.score_trace(trace, dt, succeeded))
    events, failure = evidence.events(trace, success.MIN_FINGER_OPEN_SUM_M, succeeded)
    reason = "sustained_stack" if succeeded else "timeout"
    if rejected is not None:
        reason = failure = "invalid_policy_action"
    rec.update(
        steps=len(commands), inferences=n_inferences, events=events, failure_mode=failure,
        termination_reason=reason,
        first_success_step=len(commands) if succeeded else None,
        total_sim_time_s=(start["warmup_steps"] + len(commands))*dt,
        **{key.replace("_m", "_mm"): float(trace[key][-1]*1000)
           for key in ("span_offset_m", "thick_offset_m", "planar_error_m", "up_offset_m", "support_gap_m")},
        **{key: float(trace[key][-1]) for key in ("green_tilt_deg", "red_tilt_deg", "yaw_align_deg")},
    )
    for name in CAMERAS:
        Image.fromarray(_rgb(env.scene[name])).save(args.out_dir / f"ep{ep:03d}_end_{name}.png")
    rec.update(status="succeeded" if succeeded else "failed", succeeded=succeeded)


def _host_card_id(host, gpu_uuid):
    """The same CUDA ordinal or model name alone does not identify a host and GPU."""
    if not host or gpu_uuid is None:
        return None
    uid = str(gpu_uuid).strip().lower().removeprefix("gpu-")
    if not uid.strip("0-") or uid in ("none", "unknown"):
        return None
    return evidence.fingerprint({"scope": "house-assembly-v1", "host": host, "card": uid})


def _runtime(device):
    import isaaclab
    import torch

    def installed(name):
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            return None

    properties = torch.cuda.get_device_properties(device) if torch.device(device).type == "cuda" else None
    sim_version = installed("isaacsim")
    if not sim_version:
        # Standalone kit installations can lack wheel metadata.
        try:
            from isaacsim.core.version import get_version

            sim_version = get_version()[0]
        except (ImportError, RuntimeError, OSError):
            pass
    # The machine name and GPU UUID never enter the log in plaintext.
    return dict(
        host_card_sha256=_host_card_id(platform.node(), getattr(properties, "uuid", None)),
        gpu_name=getattr(properties, "name", None),
        capability=[properties.major, properties.minor] if properties else None,
        cuda=torch.version.cuda, isaaclab=isaaclab.__version__, isaacsim=sim_version,
        lerobot=installed("lerobot"),
    )


def _header(env, args, split, startup, success):
    import torch
    from simulator.utils.rollout_log import asset_pose, file_sha256

    here = Path(__file__).resolve()
    cfg = env.cfg
    files = [here, Path(evidence.__file__), Path(evidence.t039.__file__), Path(success.__file__),
             Path(startup.__file__), Path(inspect.getfile(type(cfg))), Path(inspect.getfile(type(cfg).__bases__[0]))]
    sources = {f.name: file_sha256(f) for f in files}
    model = {p: file_sha256(args.model_dir / p) for p in ("model/model.safetensors", "model/config.json", "stats.npz")}
    settings = dict(
        task=TASK, num_envs=env.num_envs, step_dt_s=float(env.step_dt), physics_dt_s=float(env.physics_dt),
        decimation=cfg.decimation, render_interval=cfg.sim.render_interval,
        requested_aa=cfg.sim.render.antialiasing_mode, actual_aa=env.sim.get_setting("/rtx/post/aa/op"),
        camera_period_s={name: env.scene[name].cfg.update_period for name in CAMERAS},
        num_start_renders=1, episode_length_s=args.episode_length_s, settle_steps=success.DEFAULT_SETTLE_STEPS,
        device=str(env.device), torch_version=str(torch.__version__), control="joint_position",
        solver_type=cfg.sim.physx.solver_type, scene_seed=cfg.seed, runtime=_runtime(env.device),
    )
    return dict(
        **split, **settings, eval_file=str(here), eval_sha256=sources[here.name], source_sha256=sources,
        protocol_sha256=evidence.fingerprint({"settings": settings, "source": sources}),
        checkpoint=str(args.model_dir / "model"), model_files_sha256=model, model_sha256=model["model/model.safetensors"],
        action_horizon=args.action_horizon, robot_base=asset_pose(env.scene, "robot", 0), fixed_objects={},
        case_seed_rule="sha256(split_seed + '/' + case_id)[0:8] as hex integer & 0x7fffffff",
    )


def _save_summary(args, header, cases, records, elapsed):
    summary = {
        **header, "model_dir": str(args.model_dir), "rollout_log": str(args.rollout_log),
        "planned_ids": [c["case_id"] for c in cases], "elapsed_s": round(elapsed, 2),
        **evidence.aggregate(records, len(cases), header["split_count"]), "episodes": records,
    }
    summary["complete"] = summary["complete"] and args.episode_length_s == 20.0 and header.get("manifest_sha256") is not None
    path = args.out_dir / "summary.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)
    return summary


def _evaluate(env, args, split, cases, startup, success):
    from simulator.utils.rollout_log import RolloutLogWriter

    started = time.perf_counter()
    dt = float(env.step_dt)
    max_steps = round(args.episode_length_s / dt)
    if env.cfg.decimation != 1 or not math.isclose(dt, 1/60, abs_tol=1e-9):
        raise ValueError("Sustained success requires one 60 Hz physics tick per step")
    if max_steps < 1 or not math.isclose(max_steps*dt, args.episode_length_s, abs_tol=1e-7):
        raise ValueError("Episode length must be a positive integer number of steps")
    policy, stats = _load_policy(args.model_dir, args.device)
    if not 1 <= args.action_horizon <= policy.config.chunk_size:
        raise ValueError("Invalid action horizon for this checkpoint")
    env.reset(seed=split["seed"])
    header = _header(env, args, split, startup, success)
    records = []
    writer = RolloutLogWriter(args.rollout_log, header)
    try:
        for i, case in enumerate(cases):
            rec = dict(
                episode=i, case_id=case["case_id"], category=case["category"],
                case_seed=evidence.case_seed(split["seed"], case["case_id"]), status="invalid",
                succeeded=None, failure_mode=None, completion_time_s=None, cum_jerk_rad_s2=None,
                rms_jerk_rad_s3=None, planar_error_mm=None, start=None, start_sha256=None, trace_file=None,
            )
            try:
                _run_case(env, policy, stats, case, rec, args, max_steps, startup, success)
            except InvalidCase as exc:
                rec["termination_reason"] = str(exc)
            except Exception as exc:
                rec["termination_reason"] = f"{type(exc).__name__}: {exc}"
                raise
            finally:
                if rec["status"] == "invalid":
                    rec.update(succeeded=None, completion_time_s=None, rms_jerk_rad_s3=None, cum_jerk_rad_s2=None,
                               first_success_step=None)
                start = rec["start"]
                factors = {}
                if start:
                    factors = {"object_position": start["object_position"], "lighting": {"rect_light": start["lighting"]}}
                writer.write_episode(i, "aborted" if rec["status"] == "invalid" else rec["status"], factors,
                                     instruction=start["instruction"] if start else None)
                writer.flush()
                records.append(rec)
                summary = _save_summary(args, header, cases, records, time.perf_counter()-started)
                print(f"[{i+1}/{len(cases)}] {case['case_id']} {rec['status']} {rec['termination_reason']}", flush=True)
        print(json.dumps({k: summary[k] for k in ("valid_cases", "invalid_cases", "succeeded", "success_rate", "complete")}))
        if summary["invalid_cases"]:
            raise RuntimeError("Invalid measurements: inspect summary.json and rerun before comparison")
    finally:
        writer.close()


def main():
    from isaaclab.app import AppLauncher

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--rollout-log", type=Path, required=True)
    parser.add_argument("--action-horizon", type=int, default=20)
    parser.add_argument("--episode-length-s", type=float, default=20.0)
    parser.add_argument("--max-cases", type=int, default=0, help="Nonzero limits are diagnostic only")
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if not args.enable_cameras:
        parser.error("Paired ACT evaluation requires --enable_cameras for front and wrist RGB")
    cases, split = evidence.read_cases(args.cases)
    if args.max_cases < 0 or not 0 < args.episode_length_s <= 20:
        parser.error("Expected --max-cases >= 0 and a duration in (0,20] seconds")
    if args.max_cases:
        cases = cases[:args.max_cases]
    if (args.out_dir.exists() and any(args.out_dir.iterdir())) or args.rollout_log.exists():
        parser.error("Choose an empty --out-dir and an unused --rollout-log to preserve existing evidence")
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success

        cfg = parse_env_cfg(TASK, device=args.device, num_envs=1)
        cfg.seed = split["seed"]
        cfg.use_joint_position_actions()
        # The evaluator owns its evidence files. Isaac Lab's default recorder
        # would contend for the same HDF5 path across concurrent runs.
        cfg.recorders = None
        cfg.terminations.success = None
        cfg.terminations.time_out = None
        for name in CAMERAS:
            getattr(cfg.scene, name).update_latest_camera_pose = True
        env = gym.make(TASK, cfg=cfg).unwrapped
        try:
            args.out_dir.mkdir(parents=True, exist_ok=True)
            _evaluate(env, args, split, cases, startup, success)
        finally:
            env.close()
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
