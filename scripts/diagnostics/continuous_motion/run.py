"""Isolated interface pretest. Does not modify the course recorder or policy."""

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

root = Path(__file__).resolve().parents[3]
launch_dir = Path.cwd()
parser = argparse.ArgumentParser()
parser.add_argument("output", type=Path)
parser.add_argument("--lab", type=Path, default=root / "dependencies/IsaacLab")
parser.add_argument(
    "--suite", choices=("physics", "baseline", "timing", "errors"), default="baseline"
)
args = parser.parse_args()
out = args.output.resolve()
out.mkdir(exist_ok=False, parents=True)
v = Path(sys.prefix)
sys.path[:0] = [
    str(root / "packages/simulator/src"),
    str(v / "leisaac/source/leisaac"),
] + [
    str(args.lab.resolve() / "source" / name)
    for name in (
        "isaaclab",
        "isaaclab_assets",
        "isaaclab_tasks",
        "isaaclab_rl",
        "isaaclab_mimic",
        "isaaclab_contrib",
    )
]
os.chdir(out)
sys.argv = sys.argv[:1]
from isaaclab.app import AppLauncher  # noqa: E402 - SDK paths and argv must be ready

kit = "--/renderer/multiGpu/enabled=false"
if os.name == "nt":
    kit += " --/app/vulkan=false --d3d12"
app = AppLauncher(headless=True, device="cuda:0", kit_args=kit).app
env = None


def git_info(*args):
    """Log this worktree even when the output directory is outside the repo."""
    try:
        return subprocess.check_output(
            ["git", "--no-optional-locks", *args],
            cwd=root,
            encoding="utf-8",
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main():
    global env
    import numpy as np
    import torch
    import gymnasium as gym
    import isaaclab
    import simulator.tasks  # register the environment
    from isaaclab_tasks.utils import parse_env_cfg
    from signals import (
        reference,
        scenario,
        OFFSETS,
        CLOSE,
        HZ,
        REFERENCE,
        physical_trials,
    )

    task = "HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0"
    from signals import suites

    physics = args.suite == "physics"
    groups = [["A"]] if physics else suites(args.suite)
    n = 1 if physics else 9 * len(groups)
    cfg = parse_env_cfg(task, device="cuda:0", num_envs=n)
    cfg.use_joint_position_actions()
    cfg.seed = 17
    cfg.recorders = None
    cfg.terminations.success = cfg.terminations.time_out = None
    cfg.num_rerenders_on_reset = 5
    cfg.scene.front = cfg.scene.wrist = None
    cfg.observations.policy.front = cfg.observations.policy.wrist = None
    cfg.events.domain_randomize_1.params.update(
        intensity_range=(5000.0, 5000.0), color_temperature_range=(5600.0, 5600.0)
    )
    cfg.events.domain_randomize_2.params["weights"] = {"name": 1.0, "color": 0.0}
    names = [r["name"] for r in REFERENCE] + ["storage_box"]
    cfg.scene.robot.spawn.activate_contact_sensors = True
    for name in names:
        getattr(cfg.scene, name).spawn.activate_contact_sensors = True
    print(
        "START", task, sys.executable, simulator.__file__, isaaclab.__file__, flush=True
    )
    env = gym.make(task, cfg=cfg).unwrapped
    robot = env.scene["robot"]
    dt = env.step_dt
    assert abs(dt - 1 / HZ) < 1e-9 and abs(env.physics_dt - dt) < 1e-9
    view = robot.root_physx_view
    sv = env.sim.physics_sim_view
    hand = robot.body_names.index("panda_hand")
    assert robot.body_names[-2:] == ["panda_leftfinger", "panda_rightfinger"]

    def pattern(path):
        return path.replace("/env_0/", "/env_*/")

    filters = [pattern(env.scene[k].root_physx_view.prim_paths[0]) for k in names]
    cv = [
        sv.create_rigid_contact_view(
            "/World/envs/env_*/Robot/" + link, filter_patterns=filters
        )
        for link in robot.body_names
    ]
    print("SENSORS", filters, cv[0].sensor_count, cv[0].filter_count, flush=True)
    assert all(c.filter_count == 4 and c.sensor_count == n for c in cv)
    origins = env.scene.env_origins
    ranges = env.event_manager.get_term_cfg("domain_randomize_0").params["pose_ranges"]

    def layout(target=None, dx=0):
        for j, (key, (x, y)) in enumerate(
            zip(names, [[3.227, 0.902], [3.414, 0.751], [3.518, 0.852]])
        ):
            a, b, _ = getattr(cfg.scene, key).init_state.pos
            if j == target:
                x += dx * 0.001
            ranges[key] = {"x": (x - a, x - a), "y": (y - b, y - b), "z": (0.0, 0.0)}

    layout()

    def ten(x):
        return torch.as_tensor(x, dtype=torch.float32, device="cuda:0")

    def array(x):
        return x.detach().cpu().numpy()

    def step(a):
        _, _, done, timeout, _ = env.step(a)
        assert not (done.any() or timeout.any())

    def objects():
        result = torch.stack([env.scene[k].data.root_state_w[:, :7] for k in names], 1)
        result[:, :, :3] -= origins[:, None]
        return result

    def feedback(vref):
        M = view.get_generalized_mass_matrices()[:, :7, :7]
        vel = (vref - robot.data.joint_vel[:, :7]).unsqueeze(-1)
        robot.set_joint_velocity_target(
            torch.clamp(vref + 3 * (M @ vel).squeeze(-1), -2.0, 2.0),
            joint_ids=slice(0, 7),
        )

    assert all(
        g[0] == "A" and len(set(g)) == len(g) and len(g) == len(groups[0])
        for g in groups
    )
    meta = dict(
        suite=args.suite,
        launch_dir=str(launch_dir),
        worktree=str(root),
        git_head=git_info("rev-parse", "HEAD"),
        git_status=git_info("status", "-sb"),
        python=sys.executable,
        modules={
            name: getattr(sys.modules.get(name), "__file__", None)
            for name in ("simulator", "isaaclab", "leisaac", "signals")
        },
        task=task,
        sim=importlib.metadata.version("isaacsim"),
        dt=dt,
        device=torch.cuda.get_device_name(0),
        names=names,
        bodies=robot.body_names,
        positions=array(origins).tolist(),
        base="B",
        groups=groups,
        stiffness=array(view.get_dof_stiffnesses())[0].tolist(),
        damping=array(view.get_dof_dampings())[0].tolist(),
    )
    (out / "manifest.json").write_text(json.dumps(meta, indent=2))

    def jobs():
        if physics:
            for folder, i, rep, dx, case in physical_trials():
                layout(i, dx)
                yield (
                    ("A",),
                    [(i, rep)],
                    [reference(i, case, folder)],
                    out / folder,
                    case,
                )
        else:
            conditions = [(i, rep) for rep in range(3) for i in range(3)] * len(groups)
            refs = [reference(i) for i, _ in conditions]
            for batch in zip(*groups):
                yield batch, conditions, refs, out, None

    measured = None
    for batch, conditions, refs, directory, case in jobs():
        action = np.stack([r[0] for r in refs], 1)
        vref = ten(np.stack([r[1] for r in refs], 1))
        label = batch[0]
        env.reset(seed=17)
        for i, name in enumerate([] if physics else names[:3]):
            block = env.scene[name]
            pose = block.data.root_state_w[:, :7].clone()
            pose[:, 0] += ten(
                [OFFSETS[r] * 0.001 if j == i else 0 for j, r in conditions]
            )
            block.write_root_pose_to_sim(pose)
        warm = torch.cat((robot.data.default_joint_pos[:, :7], ten(np.ones((n, 1)))), 1)
        for _ in range(44):
            feedback(ten(np.zeros((n, 7))))
            step(warm)
        initial = array(objects())
        start = ten(np.column_stack((action[0, :, :7], np.full((n, 2), 0.04))))
        robot.write_joint_state_to_sim(start, torch.zeros_like(start))
        # Clear residual velocity targets after the common initialization.
        robot.set_joint_velocity_target(torch.zeros_like(start))
        base = measured if label == "C" else action
        cmd = ten(
            np.stack([scenario(batch[m // 9], base[:, m]) for m in range(n)], axis=1)
        )
        frames = []
        for k, a in enumerate(cmd):
            if label == "A":
                feedback(vref[k])
            step(a)
            handpose = robot.data.body_state_w[:, hand, :7].clone()
            handpose[:, :3] -= origins
            force = torch.stack([c.get_contact_force_matrix(dt=dt) for c in cv], 1)
            frames.append(
                (
                    robot.data.joint_pos.clone(),
                    robot.data.joint_vel.clone(),
                    handpose,
                    objects(),
                    force,
                    view.get_dof_velocity_targets().clone(),
                    view.get_dof_position_targets().clone(),
                )
            )
        values = {
            k: array(torch.stack(tensors))
            for k, tensors in zip(
                ["q", "v", "hand", "obj", "pf", "vt", "qt"], zip(*frames)
            )
        }
        if label != "A":
            assert np.max(abs(values["vt"][:, :, :7])) == 0
        assert np.allclose(values["qt"][:, :, :7], array(cmd)[:, :, :7], atol=1e-6)
        if label == "A":
            measured = action.copy()
            measured[:, :, :7] = values["q"][:, :, :7]
        rise = []
        for m, (i, rep) in enumerate(conditions):
            data = {k: x[:, m] for k, x in values.items()}
            z = data["obj"][:, i, 2]
            rise.append(round(float(1000 * (z.max() - z[53]))))
            folder = directory / f"lane{m // 9}" if len(groups) > 1 else directory
            folder.mkdir(exist_ok=True)
            tag = case or batch[m // 9]
            np.savez_compressed(
                folder / f"{i}_{tag}_{rep}.npz",
                **data,
                t=(np.arange(len(cmd)) - CLOSE) / HZ,
                initial=initial[m],
                cmd=array(cmd[:, m]),
            )
        print("RESULT", batch, rise, flush=True)
    (out / "complete.txt").write_text("OK")
    print("COMPLETE", flush=True)


try:
    import torch

    with torch.inference_mode():
        main()
except BaseException:
    traceback.print_exc()
    raise
finally:
    if env is not None:
        env.close()
    app.close()
