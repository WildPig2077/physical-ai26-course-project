"""T016. Replay absolute joint commands in a single diagnostic scene, without a policy."""

import argparse
import json
import runpy
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BLOCKS = ("green_block", "blue_block", "red_block")
CENTERS = ((3.25, .95, .45), (3.4, .8, .45), (3.5, .9, .45))
PARAMS = ("dampings", "stiffnesses", "max_forces", "max_velocities")


def parser():
    p = argparse.ArgumentParser()
    p.add_argument("--side", choices=("demo", "rollout"), required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--steps", type=int, default=30)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--headless", action="store_true")
    p.add_argument("--enable_cameras", action="store_true")
    p.add_argument("--kit_args", default="--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
                   if sys.platform == "win32" else "")
    return p


def write(path, data):
    path.write_text(json.dumps(data, allow_nan=False, indent=2), encoding="utf8")


def params(robot):
    values = {k: getattr(robot.root_physx_view, "get_dof_" + k)()[0].tolist() for k in PARAMS}
    if any(len(v) != 9 or not np.isfinite(v).all() for v in values.values()):
        raise ValueError("Missing or invalid PhysX joint parameters")
    return values


def snapshot(env):
    origin = env.scene.env_origins[0]
    poses = {}
    for name in ("robot", *BLOCKS, "storage_box"):
        state = env.scene[name].data.root_state_w[0].clone()
        state[:3] -= origin
        poses[name] = state.tolist()
    return poses


def sample(robot, step, cmd):
    view = robot.root_physx_view
    q = view.get_dof_positions()[0].tolist()
    return dict(step=step, command=cmd.tolist(), q=q, dq=view.get_dof_velocities()[0].tolist(),
                target=view.get_dof_position_targets()[0].tolist(), error=(q[:7] - cmd[:7]).tolist())


def launch(args, measure, centers=CENTERS):
    if args.steps < 1:
        raise ValueError("Need at least one step")
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.argv = sys.argv[:1]
    sys.path.insert(0, str(ROOT / "packages/simulator/src"))
    from isaaclab.app import AppLauncher

    app = AppLauncher(headless=args.headless, enable_cameras=args.enable_cameras,
                      device=args.device, kit_args=args.kit_args).app
    env = None
    try:
        import gymnasium as gym
        import torch
        import simulator.tasks  # noqa: F401
        from simulator import FRANKA_JOINT_NAMES
        from simulator.tasks.toy_blocks_collection.toy_blocks_collection_env_cfg import ToyBlocksCollectionEnvCfg

        if args.side == "demo":
            task = "HCIS-ToyBlocksCollection-SingleArm-v0"
            cfg = ToyBlocksCollectionEnvCfg()
        else:
            ev = runpy.run_path(str(ROOT / "eval/toy_blocks_collection_eval.py"), run_name="diagnostic_eval")
            task = ev["TASK_ID"]
            cfg = ev["ToyBlocksCollectionEvalEnvCfg"]()
            cfg.num_rerenders_on_reset = 5
        cfg.use_joint_position_actions()
        cfg.sim.device, cfg.scene.num_envs, cfg.seed = args.device, 1, args.seed
        cfg.recorders = None
        cfg.scene.robot.spawn.activate_contact_sensors = True
        if not args.enable_cameras:
            cfg.scene.front = cfg.scene.wrist = None
            cfg.observations.policy.front = cfg.observations.policy.wrist = None
        # Pin object positions and lighting before reset so even the first frame is paired.
        for name, xyz in zip(BLOCKS, centers, strict=True):
            getattr(cfg.scene, name).init_state.pos = tuple(map(float, xyz))
            cfg.events.domain_randomize_0.params["pose_ranges"][name] = {"x": (0., 0.), "y": (0., 0.)}
        cfg.events.domain_randomize_1.params.update(intensity_range=(5000., 5000.),
                                                   color_temperature_range=(5600., 5600.))
        cfg.events.domain_randomize_2.params["weights"] = {"name": 1., "color": 0.}
        env = gym.make(task, cfg=cfg).unwrapped
        robot = env.scene["robot"]
        if robot.joint_names != FRANKA_JOINT_NAMES or cfg.decimation != 1:
            raise RuntimeError("Unexpected joint order or decimation")
        meta = dict(side=args.side, seed=args.seed, task=task, dt=env.physics_dt, joints=robot.joint_names,
                    links=robot.body_names, initialized=params(robot), status="pretest_only")
        with torch.inference_mode(), (args.out / "trace.jsonl").open("x", encoding="utf8") as stream:
            def emit(row):
                print(json.dumps(row, allow_nan=False), file=stream, flush=True)
            measure(env, robot, args, meta, emit)
        write(args.out / "summary.json", meta)
        print("ALL_DONE", flush=True)
    finally:
        if env is not None:
            env.close()
        app.close(skip_cleanup=True)


def commands(path, steps, empty_j2=-26):
    if path is None:
        seq = np.tile(np.deg2rad([0, empty_j2, 0, -135, 0, 90, 45]), (steps, 1))
        seq[:, 0] = .04 * np.sin(np.linspace(0, np.pi, steps))
        return np.column_stack((seq, np.ones(steps))).astype(np.float32), CENTERS
    with np.load(path, allow_pickle=False) as data:
        # Issue 6 integration archive: q,dq,robot root,green,blue,red,box (13 values per root).
        seq = data["actions"][:steps, 0].astype(np.float32)
        roots = data["start"][0, 18:].reshape(5, 13)
        centers = roots[1:4, :3] - roots[0, :3] + [3.3, .35, .28]
    if (seq.shape != (steps, 8) or not np.isfinite(seq).all() or not np.isfinite(centers).all()
            or not np.isin(seq[:, 7], [-1., 1.]).all()):
        raise ValueError("Invalid or short replay")
    return seq, centers


def measure(env, robot, args, meta, emit):
    import torch

    meta.update(steps=args.steps, legacy=args.legacy, replay=str(args.replay) if args.replay else None)
    if args.legacy:
        robot.write_joint_damping_to_sim(damping=10.0)
    if not args.replay:
        robot.data.default_joint_pos[0, 1] = float(args.seq[0, 1])
    sim = env.sim.physics_sim_view
    sensors = [sim.create_rigid_contact_view("/World/envs/env_0/Robot/" + name,
               filter_patterns=["/World/envs/env_0/Scene/" + b for b in BLOCKS])
               for name in robot.body_names]
    if any((v.sensor_count, v.filter_count) != (1, 3) for v in sensors):
        raise RuntimeError("Missing robot/block contact filter")
    env.reset(seed=args.seed)
    meta.update(reset=params(robot), initial=snapshot(env))
    emit(sample(robot, 0, args.seq[0]))
    for i, cmd in enumerate(args.seq, 1):
        _, _, done, timeout, _ = env.step(torch.as_tensor(cmd[None], device=env.device).clone())
        if done.any() or timeout.any():
            raise RuntimeError(f"Early reset at {i}")
        row = sample(robot, i, cmd)
        row["block_force_N"] = torch.stack([v.get_contact_force_matrix(dt=env.physics_dt).reshape(3, 3)
                                            for v in sensors]).norm(dim=-1).tolist()
        row["net_N"] = torch.cat([v.get_net_contact_forces(dt=env.physics_dt).reshape(1, 3)
                                  for v in sensors]).norm(dim=-1).tolist()
        if i == 1:
            meta["first_action"] = params(robot)
        if cmd[7] < 0 and "close" not in meta:
            meta["close"] = dict(step=i, params=params(robot))
        fingers = [row["block_force_N"][robot.body_names.index("panda_" + s + "finger")]
                   for s in ("left", "right")]
        if cmd[7] < 0 and "grasp" not in meta and (np.min(fingers, axis=0) > 0).any():
            meta["grasp"] = dict(step=i, params=params(robot))
        emit(row)
    env.reset(seed=args.seed)
    meta["next_reset"] = params(robot)


def grasp_step(rows, links):
    fingers = [links.index(f"panda_{s}finger") for s in ("left", "right")]
    forces = np.array([r["block_force_N"] for r in rows])
    if forces.shape != (len(rows), len(links), 3) or not np.isfinite(forces).all() or (forces < 0).any():
        raise ValueError("Invalid finger/block evidence")
    paired = (forces[:, fingers, :] > 0).all(axis=1).any(axis=1)
    return next((r["step"] for r, hit in zip(rows, paired) if hit and r["command"][7] == -1), None)


def compare(demo, rollout):
    """Summarize measured differences, leaving tolerance selection to the paired pilot."""
    sides, missing = [], []
    for path, expected in ((demo, "demo"), (rollout, "rollout")):
        meta = json.loads((path / "summary.json").read_text(encoding="utf8"))
        rows = [json.loads(line) for line in (path / "trace.jsonl").read_text(encoding="utf8").splitlines()]
        if meta["side"] != expected or len(rows) < 2 or [r["step"] for r in rows] != list(range(len(rows))):
            raise ValueError("Missing or unordered trial")
        if len(rows) != meta.get("steps", len(rows) - 1) + 1:
            raise ValueError("Truncated trial")
        for name in ("robot", *BLOCKS, "storage_box"):
            state = meta["initial"][name]
            if len(state) != 13 or not np.isfinite(state).all():
                raise ValueError("Incomplete scene readback")
        phases = {k: meta[k] for k in ("initialized", "reset", "first_action", "next_reset")}
        if meta["replay"]:
            step = grasp_step(rows[1:], meta["links"])
            if "grasp" in meta:
                if step is None or step != meta["grasp"]["step"]:
                    raise ValueError("Grasp readback does not match bilateral block contact")
                phases["grasp"] = meta["grasp"]["params"]
            else:
                missing.append(expected + ".grasp")
        for values in phases.values():
            for k in PARAMS:
                if len(values[k]) != 9 or not np.isfinite(values[k]).all():
                    raise ValueError("Incomplete parameter readback")
        data = {k: np.array([r[k] for r in rows]) for k in ("command", "q", "dq", "target")}
        for k, values in data.items():
            if values.shape != (len(rows), 8 if k == "command" else 9) or not np.isfinite(values).all():
                raise ValueError("Incomplete trajectory")
        # Reset may retain a stale target until the first action is applied.
        cmds, targets = data["command"][1:], data["target"][1:]
        if (not np.isin(cmds[:, 7], [-1., 1.]).all()
                or not np.array_equal(cmds[:, :7], targets[:, :7])
                or not np.allclose(targets[:, 7:], np.where(cmds[:, 7:] > 0, .04, 0), rtol=0, atol=1e-8)):
            raise ValueError("PhysX targets do not match commands")
        net = np.array([r["net_N"] for r in rows[1:]])
        if net.shape != (len(rows) - 1, len(meta["links"])) or not np.isfinite(net).all():
            raise ValueError("Incomplete contact evidence")
        sides.append((meta, phases, data, float(net.max())))
    (a, pa, x, fa), (b, pb, y, fb) = sides
    if (any(a[k] != b[k] for k in ("seed", "dt", "joints", "links", "initial"))
            or bool(a["replay"]) != bool(b["replay"]) or not np.array_equal(x["command"], y["command"])
            or not np.array_equal(x["target"][1:], y["target"][1:])
            or any(not np.array_equal(x[k][0], y[k][0]) for k in ("q", "dq"))):
        raise ValueError("Unpaired initial conditions or commands")
    diff = {phase: [k for k in PARAMS if pa[phase][k] != pb[phase][k]] for phase in pa if phase in pb}
    return dict(status="incomplete" if missing else "pretest_only", missing=missing,
                steps=len(x["q"]) - 1, legacy=a["legacy"],
                exclude_empty=not a["replay"] and max(fa, fb) > 0, peak_net_N=[fa, fb],
                parameter_differences=diff,
                max_abs_delta={k: np.abs(x[k] - y[k]).max(axis=0).tolist() for k in ("q", "dq")})


if __name__ == "__main__" and sys.argv[1:2] == ["compare"]:
    p = argparse.ArgumentParser()
    p.add_argument("demo", type=Path)
    p.add_argument("rollout", type=Path)
    paths = p.parse_args(sys.argv[2:])
    print(json.dumps(compare(paths.demo, paths.rollout), allow_nan=False, indent=2))
elif __name__ == "__main__":
    p = parser()
    p.add_argument("--legacy", action="store_true", help="Emulate the old demonstration scalar write")
    p.add_argument("--replay", type=Path, help="Issue 6 integration NPZ, environment 0")
    p.add_argument("--empty-j2", type=int, choices=(-35, -26), default=-26,
                   help="Empty trial only. -35 reproduces the rear-wall contact control.")
    args = p.parse_args()
    if args.legacy and args.side != "demo":
        p.error("--legacy is a demo-only control")
    args.seq, xyz = commands(args.replay, args.steps, args.empty_j2)
    launch(args, measure, xyz)
