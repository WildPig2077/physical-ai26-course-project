"""Independent 8D replay. No student or teacher acts during the recorded window.

common uses the new paired reset. first-state is a diagnostic intervention on q.
historical replays the original seed/slots and computes ONLY the five omitted
teacher commands before consuming the file. It never counts an unrecorded slot.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np

if __package__:
    from . import house_recording_order as order
    from . import house_replay_data as data
else:
    import house_recording_order as order
    import house_replay_data as data


class Contacts:
    """Independent load evidence. The geometric predicate does not see any forces."""

    def __init__(self, env):
        import omni.usd
        from pxr import Usd, UsdPhysics

        scene = omni.usd.get_context().get_stage()
        walls, tables = [], []
        origin = "/World/envs/env_0/"
        for prim in Usd.PrimRange.Stage(scene, Usd.TraverseInstanceProxies()):
            name = str(prim.GetPath())
            if not name.startswith(origin) or not prim.HasAPI(UsdPhysics.CollisionAPI):
                continue
            if not prim.GetAttribute("physics:collisionEnabled").Get():
                continue
            if "/Assembly523/" in name and any(k in name for k in ("/New46/", "/New47/", "/New_048/")):
                walls.append(name)
            if "/Scene/table/" in name:
                tables.append(name)
        # The table is a merged collision. Child meshes do not expose their
        # own GPU contact filters. Read the merged shape exactly once.
        tables = [s for s in tables if not any(s.startswith(p + "/") for p in tables)]
        if len(walls) != 3 or len(tables) != 1:
            raise RuntimeError(f"Incomplete wall/table filters: {walls}, {tables}")
        self.views = []
        self.filters = {"walls": walls, "table": tables}
        self.dt = env.physics_dt
        physics = env.sim.physics_sim_view
        for i in range(env.num_envs):
            prefix = f"/World/envs/env_{i}/"
            wall = [s.replace(origin, prefix) for s in walls]
            table = [s.replace(origin, prefix) for s in tables]
            fingers = [prefix + "Robot/panda_" + name + "finger" for name in ("left", "right")]
            green, red = [env.scene[name].root_physx_view.prim_paths[i] for name in data.BLOCKS]

            def bind(body, targets, count=1):
                view = physics.create_rigid_contact_view(body, filter_patterns=targets)
                if (view.sensor_count, view.filter_count) != (count, len(targets)):
                    raise RuntimeError(f"Bad contact view {body} for {targets}")
                return view

            self.views.append((bind(red, [green, *fingers, *table]), bind(green, [*fingers, *table]),
                               bind(prefix+"Robot/panda*", wall, len(env.scene["robot"].body_names))))

    def sample(self):
        import torch

        values = []
        for red, green, links in self.views:
            r = red.get_contact_force_matrix(dt=self.dt)[0]
            g = green.get_contact_force_matrix(dt=self.dt)[0]
            w = links.get_contact_force_matrix(dt=self.dt)
            values.append(torch.stack((
                r[0, 2], g[2:, 2].sum(), r[3:, 2].sum(), r[1].norm(), r[2].norm(),
                g[:2].norm(dim=1).max(), w.norm(dim=-1).max(),
            )))
        return torch.stack(values)


def _state(env):
    robot = env.scene["robot"].data
    return robot.joint_pos.clone(), robot.joint_vel.clone()


def _historical_start(env, teacher, rows, contacts):
    """Re-run the actual randomization stream. Check live XY, text and lighting."""
    import torch
    from simulator.tasks.house_assembly import startup, success
    from simulator.utils.scene_factors import light_values

    env.reset()
    teacher.reset()
    lights = light_values(env.scene, "rect_light", list(range(env.num_envs)))
    poses = {k: (env.scene[k].data.root_pos_w - env.scene.env_origins).tolist() for k in data.BLOCKS}
    states = []
    for i, row in enumerate(rows):
        item = dict(lighting=list(lights[i]), instruction=env.cfg.task_text(env, i),
                    object_position={k: poses[k][i] for k in data.BLOCKS})
        if row is not None:
            case = row["case"]
            xy_error = max(np.linalg.norm(np.subtract(poses[k][i][:2], row[k][0, :2])) for k in data.BLOCKS)
            item["reset_to_saved_xy_mm"] = float(1000 * xy_error)
            if (xy_error > 0.0001 or not np.allclose(lights[i], case["lighting"], atol=1e-3, rtol=0)
                    or item["instruction"] != case["instruction"]):
                raise RuntimeError(f"Historical randomization mismatch for ep {row['id']}: {item} vs {case}")
        states.append(item)
    samples, prefix = [], []
    for _ in range(startup.WARMUP_STEPS):
        action = teacher.get_action(env)
        env.step(action)
        teacher.advance()
        samples.append(contacts.sample())
        prefix.append(action.clone())
    for i, state in enumerate(states):
        state["diagnostic_prefix"] = torch.stack(prefix)[:, i].tolist()
    success.reset_stability_counter(env)
    return states, torch.stack(samples)


def _start(env, rows, mode, seed, teacher, contacts):
    import torch
    from simulator.tasks.house_assembly import startup

    if mode == "historical":
        return _historical_start(env, teacher, rows, contacts)
    samples = []
    states = startup.reset_cases(env, [r["case"] for r in rows], seed=seed,
                                 on_step=lambda _: samples.append(contacts.sample()))
    if mode == "first-state":
        # Deliberate counterfactual, not a lawful student input. Missing qdot
        # is zeroed, never estimated by reading a future demonstration frame.
        robot = env.scene["robot"]
        q = torch.as_tensor(np.stack([r["state"][0] for r in rows]), device=env.device)
        robot.write_joint_state_to_sim(q, torch.zeros_like(q))
        robot.set_joint_position_target(q)
        robot.set_joint_velocity_target(torch.zeros_like(q))
        env.scene.write_data_to_sim()
        env.sim.forward()  # no extra unrecorded physics step
        for i, record in enumerate(states):
            record["diagnostic_q_override"] = q[i].tolist()
    return states, torch.stack(samples)


def _frames(env, path, step, ids):
    from PIL import Image

    if step == 0:
        from simulator.tasks.house_assembly.startup import refresh_first_observation
        refresh_first_observation(env)
    for role in ("front", "wrist"):
        rgb = env.scene[role].data.output["rgb"].cpu().numpy()
        for slot, ep in enumerate(ids):
            if ep is not None:
                if rgb.dtype != np.uint8 or rgb[slot].shape[:2] != (480, 640) or np.ptp(rgb[slot, :, :, :3]) == 0:
                    raise RuntimeError(f"Invalid camera output {role} ep{ep} frame {step}")
                Image.fromarray(rgb[slot, :, :, :3]).save(path / f"ep{ep:03d}-{step:04d}-{role}.png")


def _run_batch(env, app, rows, mode, seed, teacher, contacts, out, images):
    import torch
    from simulator.tasks.house_assembly import success

    ids = [r["id"] if r is not None else None for r in rows]
    live = next(row for row in rows if row is not None)
    steps = len(live["action"])
    states, warm = _start(env, rows, mode, seed, teacher, contacts)
    if images:
        _frames(env, out, 0, ids)
    # In historical mode a missing recording is a slot with no labels.
    # Keep its robot at rest after the prefix. Never score it or reuse a demo.
    hold = torch.cat((_state(env)[0][:, :7], torch.ones((env.num_envs, 1), device=env.device)), dim=1)
    commands = hold[None].repeat(steps, 1, 1)
    for i, row in enumerate(rows):
        if row is not None:
            commands[:, i] = torch.as_tensor(row["action"], device=env.device)
    grip = live["action"][:, 7]
    switches = np.flatnonzero(np.diff(grip)) + 1
    selected = {1, steps, *(int(k)+1 for k in switches), *(int(k)+36 for k in switches)}
    if len(switches) == 2:
        selected.add(int(switches.mean()))
    robot_q, robot_dq = _state(env)
    batch = {"q": [robot_q], "dq": [robot_dq], "measurements": [], "contacts": [], "success": [],
             "stable_steps": [], "step": [], "done": [], "action": [], **{k: [] for k in data.BLOCKS}}
    initial_tick = env.episode_length_buf.clone()
    for j, action in enumerate(commands):
        if not app.is_running():
            raise RuntimeError(f"Interrupted at {ids} frame {j}")
        _, _, done, timeout, _ = env.step(action)
        batch["action"].append(env.action_manager.action.clone())
        batch["done"].append(done | timeout)
        batch["step"].append(env.episode_length_buf - initial_tick)
        batch["success"].append(success.update_house_stability(env))
        batch["stable_steps"].append(env._house_assembly_stable_steps.clone())
        batch["contacts"].append(contacts.sample())
        batch["measurements"].append(torch.stack([env._house_assembly_metrics[k] for k in data.MEASURES], dim=1))
        q, dq = _state(env)
        batch["q"].append(q)
        batch["dq"].append(dq)
        for name in data.BLOCKS:
            d = env.scene[name].data
            batch[name].append(torch.cat((d.root_pos_w - env.scene.env_origins, d.root_quat_w,
                                          d.root_lin_vel_w, d.root_ang_vel_w), dim=1))
        if images and j+1 in selected:
            _frames(env, out, j+1, ids)
    buf = {k: torch.stack(values).cpu().numpy() for k, values in batch.items()}
    if buf["done"].any():
        raise RuntimeError(f"Unexpected automatic reset in {ids}")
    warm = warm.cpu().numpy()
    for i, row in enumerate(rows):
        if row is None:
            continue
        trace = {k: v[:, i] for k, v in buf.items()}
        for field, keys in [("contacts", data.CONTACTS), ("measurements", data.MEASURES)]:
            trace.update(zip(keys, trace.pop(field).T, strict=True))
        trace["warmup_contacts"] = warm[:, i]
        result = data.summarize(row, trace, warm[:, i, -1], success.DEFAULT_SETTLE_STEPS, env.step_dt)
        path = out / f"ep{row['id']:03d}.npz"
        np.savez_compressed(path, **trace)
        result.update(start=states[i], slot=i, trace_file=path.name, trace_sha256=data.digest(path))
        yield result


def _batches(args, rows):
    if args.start == "historical":
        if args.attempts is None or args.episodes is not None:
            raise ValueError("Historical mode needs --attempts and the full original batch")
        original = order.infer_order([r["case"]["lighting"] for r in rows.values()],
                                     seed=args.seed, num_envs=args.num_envs, attempts=args.attempts)
        if original != sorted(original):
            raise ValueError("Inconsistent hard-coded reset sequence")
        indexed = dict(zip(original, rows.values(), strict=True))
        result = [[indexed.get(i+j) for j in range(args.num_envs)]
                  for i in range(0, args.attempts, args.num_envs)]
        if any(all(r is None for r in group) for group in result):
            raise ValueError("Cannot infer a complete missing round")
        return result
    eps = args.episodes if args.episodes is not None else list(rows)
    if (args.num_envs != 1 or not eps or len(set(eps)) != len(eps)
            or not set(eps).issubset(rows)):
        raise ValueError("Use exactly one paired slot and distinct, available episode IDs")
    return [[rows[i]] for i in eps]


def run(args, app):
    import gymnasium as gym
    import torch
    import isaaclab
    import simulator
    import simulator.tasks  # noqa: F401
    from isaaclab_tasks.utils import parse_env_cfg
    from simulator.datagen.state_machine.house_assembly import HouseAssemblyStateMachine
    from simulator.tasks.house_assembly import startup, success, house_assembly_env_cfg

    episodes, source = data.read_dataset(args.dataset)
    batches = _batches(args, episodes)
    planned = [r["id"] for rows in batches for r in rows if r is not None]
    task = args.task
    cfg = parse_env_cfg(task, device=args.device, num_envs=args.num_envs)
    cfg.use_joint_position_actions()
    cfg.terminations.success = cfg.terminations.time_out = None
    cfg.recorders = None
    cfg.seed = args.seed
    if args.start in ("historical", "legacy-home"):
        cfg.scene.robot.init_state.joint_pos["panda_joint2"] = startup.LEGACY_J2_RAD
    for name in (*data.BLOCKS, "robot"):
        getattr(cfg.scene, name).spawn.activate_contact_sensors = True
    if not args.enable_cameras:
        cfg.scene.wrist = cfg.scene.front = None
        cfg.observations.policy.wrist = cfg.observations.policy.front = None
    env = gym.make(task, cfg=cfg).unwrapped
    try:
        if (env.action_manager.total_action_dim != 8 or not np.isclose(env.physics_dt, 1 / 60)
                or env.step_dt != env.physics_dt):
            raise ValueError("Expected one 60 Hz physics update per eight-dimensional action")
        if list(env.scene["robot"].data.joint_names) != list(simulator.FRANKA_JOINT_NAMES):
            raise ValueError("Invalid joint name ordering")
        import inspect

        teacher = None
        if args.start == "historical":
            teacher = HouseAssemblyStateMachine(legacy_start=True)
            teacher.setup(env)
        else:
            env.reset(seed=args.seed)
        contacts = Contacts(env)
        report = dict(
            dataset=args.dataset.name, dataset_hashes=source, start_mode=args.start, task=task,
            sources={Path(p).name: data.digest(Path(p)) for p in
                     [__file__, data.__file__, order.__file__, startup.__file__, success.__file__,
                      house_assembly_env_cfg.__file__, inspect.getfile(HouseAssemblyStateMachine)]},
            assets={name: data.digest(Path(getattr(cfg.scene, name).spawn.usd_path)) for name in data.BLOCKS},
            simulator_root=str(Path(simulator.__file__).resolve()), isaaclab_root=str(Path(isaaclab.__file__).resolve()),
            device=torch.cuda.get_device_name(env.device), torch_version=torch.__version__,
            solver=cfg.sim.physx.solver_type, physics_dt_s=env.physics_dt, step_dt_s=env.step_dt,
            warmup_steps=startup.WARMUP_STEPS, settle_steps=success.DEFAULT_SETTLE_STEPS,
            seed=args.seed, num_envs=args.num_envs, cameras=args.enable_cameras, filters=contacts.filters,
            configured_j2_rad=cfg.scene.robot.init_state.joint_pos["panda_joint2"],
            origins=env.scene.env_origins.tolist(), recorded_window_uses_only_file_actions=True, planned_ids=planned,
            estimated_teacher_prefix=args.start == "historical", initial_q_override=args.start == "first-state",
            n_missing_slots=sum(r is None for rows in batches for r in rows), episodes=[], complete=False,
        )
        out = args.out.parent
        print(f"REPLAY {args.start} N={len(planned)} GPU={report['device']}", flush=True)
        started = time.perf_counter()
        with torch.no_grad():
            for j, rows in enumerate(batches):
                seed = args.seed if teacher is not None else args.seed + rows[0]["id"]
                for rec in _run_batch(env, app, rows, args.start, seed, teacher, contacts, out, args.enable_cameras):
                    rec.update(round_index=j, seed=seed)
                    report["episodes"].append(rec)
                    print("EP", rec["episode_index"], "step", rec["first_sustained_step"],
                          "end", rec["final_sustained_ok"], "support", rec["last_terminal_support_steps"],
                          "wall", rec["action_wall_steps"], "dq0", rec["max_start_error_rad"], flush=True)
                entries = report["episodes"]
                report.update(
                    replayed_episodes=len(entries), valid_episodes=sum(r["valid"] for r in entries),
                    ever_passed=sum(r["first_sustained_step"] is not None for r in entries),
                    passed_episodes=sum(r["final_sustained_ok"] is True for r in entries),
                    physical_passes=sum(r["verified_physical_end"] for r in entries),
                    elapsed_s=time.perf_counter()-started,
                    complete=([r["episode_index"] for r in entries] == planned and all(r["valid"] for r in entries)),
                )
                data.write_json(args.out, report)
        if not report["complete"]:
            raise RuntimeError("Incomplete replay. Inspect invalid episodes.")
        print("COMPLETE", report["passed_episodes"], "/", len(planned), "physical", report["physical_passes"], flush=True)
    finally:
        env.close()


def main():
    from isaaclab.app import AppLauncher

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--episodes", type=int, nargs="+", help="Default: all. Historical uses the entire batch.")
    parser.add_argument("--task", default="HCIS-HouseAssembly-SingleArm-v0",
                        choices=("HCIS-HouseAssembly-SingleArm-v0", "HCIS-HouseAssembly-LeftRefill-v0"))
    parser.add_argument("--start", choices=["common", "first-state", "historical", "legacy-home"], default="common")
    parser.add_argument("--seed", type=int, default=101)
    parser.add_argument("--num-envs", type=int, default=1)
    parser.add_argument("--attempts", type=int, help="Original count including unrecorded slots")
    parser.add_argument("--out", type=Path, required=True, help="JSON report in a new evidence directory")
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if args.out.suffix != ".json" or args.out.parent.exists() and any(args.out.parent.iterdir()):
        parser.error("Use a fresh output directory to preserve earlier traces")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    app = AppLauncher(vars(args)).app
    try:
        run(args, app)
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        sys.stdout.flush()
        os._exit(1)
    else:
        app.close()


if __name__ == "__main__":
    main()
