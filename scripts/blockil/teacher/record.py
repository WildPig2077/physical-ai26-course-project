"""Optional Isaac Sim rerun of one historical teacher recording group."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from planner import BATCHES, prepare

if not __debug__:
    raise RuntimeError("Physical configuration checks require Python without -O")

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("run", choices=BATCHES)
parser.add_argument("reference", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--use_lerobot_recorder", action="store_true", required=True)
args = parser.parse_args()
cases, initial_states, joints, commands = prepare(args.reference, args.run)
seed, n, batches = BATCHES[args.run]
dest = args.output.resolve()
dest.mkdir(exist_ok=False, parents=True)
os.chdir(dest)
os.environ.update(
    HF_LEROBOT_HOME=str(dest / "data"),
    HF_HOME=str(dest / "hf"),
    HF_DATASETS_DISABLE_PROGRESS_BARS="1",
    OMP_NUM_THREADS="4",
    PRIVACY_CONSENT="N",
    HF_HUB_DISABLE_TELEMETRY="1",
    HF_HUB_OFFLINE="1",
    HF_DATASETS_OFFLINE="1",
)
src = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(src / "packages/simulator/src"))
sys.argv = sys.argv[:1]
from isaaclab.app import AppLauncher

app = AppLauncher(
    headless=True,
    enable_cameras=True,
    device="cuda:0",
    kit_args="--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
    if sys.platform == "win32"
    else "",
).app
env = None


def main():
    global env
    import gymnasium as gym
    import numpy as np
    import simulator.tasks  # noqa: F401
    from isaaclab_tasks.utils import parse_env_cfg

    task = "HCIS-ToyBlocksCollection-SingleArm-v0"
    cfg = parse_env_cfg(task, device="cuda:0", num_envs=n)
    cfg.use_joint_position_actions()
    cfg.seed = 17
    from isaaclab.managers import DatasetExportMode, TerminationTermCfg
    from leisaac.enhance.datasets.lerobot_dataset_handler import LeRobotDatasetCfg
    from quality import score
    from simulator.utils.lerobot_recorder import LeRobotRecorderManager

    cfg.recorders.dataset_export_mode = DatasetExportMode.EXPORT_SUCCEEDED_ONLY
    cfg.recorders.dataset_export_dir_path = str(dest)
    cfg.recorders.dataset_filename = "demonstrations"
    cfg.terminations.success = cfg.terminations.time_out = None
    cfg.num_rerenders_on_reset = 5
    cfg.terminations.success = TerminationTermCfg(
        func=lambda env: torch.zeros(env.num_envs, dtype=torch.bool, device=env.device)
    )
    cfg.events.domain_randomize_1.params.update(
        intensity_range=(2500.0, 8000.0), color_temperature_range=(3000.0, 6500.0)
    )
    cfg.events.domain_randomize_2.params["weights"] = {"name": 1.0, "color": 0.0}
    names = ["green_block", "blue_block", "red_block", "storage_box"]
    cfg.scene.robot.spawn.activate_contact_sensors = True
    for name in names:
        getattr(cfg.scene, name).spawn.activate_contact_sensors = True
    art = cfg.scene.robot.spawn.articulation_props
    assert (
        art.solver_position_iteration_count == 8
        and art.solver_velocity_iteration_count == 0
    )
    assert (
        not cfg.sim.physx.enable_external_forces_every_iteration
        and cfg.sim.physx.solver_type == 1
    )
    # Do not override a per-object count with a global scene clamp.
    xp = cfg.sim.physx
    assert (
        xp.min_position_iteration_count,
        xp.max_position_iteration_count,
        xp.min_velocity_iteration_count,
        xp.max_velocity_iteration_count,
    ) == (1, 255, 0, 255)
    env = gym.make(task, cfg=cfg).unwrapped
    del env.recorder_manager
    dc = LeRobotDatasetCfg(repo_id="local/" + args.run, fps=60)
    env.recorder_manager = LeRobotRecorderManager(cfg.recorders, dc, env)
    # Keep all 1,615 commands. The five redraws below do not advance physics.
    env.recorder_manager._skip_frames = 0
    ds = env.recorder_manager._buffers.dataset
    ds.start_image_writer(num_processes=0, num_threads=6)
    print("DATASET", env.recorder_manager._buffers.dataset.root, flush=True)
    robot = env.scene["robot"]
    dt = env.step_dt
    assert abs(dt - 1 / 60) < 1e-9 and abs(env.physics_dt - dt) < 1e-9
    view = robot.root_physx_view
    sv = env.sim.physics_sim_view
    hand = robot.body_names.index("panda_hand")
    assert robot.body_names[-2:] == ["panda_leftfinger", "panda_rightfinger"]
    wildcard = "*" if n > 1 else "0"
    filters = [
        env.scene[k]
        .root_physx_view.prim_paths[0]
        .replace("/env_0/", f"/env_{wildcard}/")
        for k in names
    ]
    paths = [f"/World/envs/env_{wildcard}/Robot/" + b for b in robot.body_names]
    cv = [sv.create_rigid_contact_view(p, filter_patterns=filters) for p in paths]
    bv = sv.create_rigid_contact_view(filters[3], filter_patterns=filters[:3])
    assert all(c.filter_count == 4 and c.sensor_count == n for c in cv)
    assert bv.filter_count == 3 and bv.sensor_count == n
    # Additional block-block pairs, for held-object interference.
    cc = [
        sv.create_rigid_contact_view(
            filters[b], filter_patterns=[filters[i] for i in range(3) if i != b]
        )
        for b in range(3)
    ]
    assert all(c.filter_count == 2 and c.sensor_count == n for c in cc)
    origins = env.scene.env_origins
    ranges = env.event_manager.get_term_cfg("domain_randomize_0").params["pose_ranges"]

    def ten(x):
        return torch.as_tensor(x, dtype=torch.float32, device="cuda:0")

    def cpu(x):
        return x.detach().cpu().numpy().copy()

    def objects():
        result = torch.stack([env.scene[k].data.root_state_w[:, :7] for k in names], 1)
        result[:, :, :3] -= origins[:, None]
        return result

    def readback():
        palm = robot.data.body_state_w[:, hand, :7].clone()
        palm[:, :3] -= origins
        pf = torch.stack([c.get_contact_force_matrix(dt=dt) for c in cv], 1)
        bf = bv.get_contact_force_matrix(dt=dt).clone()
        net = torch.stack([c.get_net_contact_forces(dt=dt) for c in cv], 1)
        return (
            robot.data.joint_pos.clone(),
            robot.data.joint_vel.clone(),
            palm,
            objects(),
            pf,
            bf,
            net,
            view.get_dof_velocity_targets().clone(),
            view.get_dof_position_targets().clone(),
            torch.stack([c.get_contact_force_matrix(dt=dt) for c in cc], 1),
        )

    meta = {
        "task": task,
        "sim": "Isaac Sim 5.1.0",
        "dt": dt,
        "device": torch.cuda.get_device_name(0),
        "names": names,
        "bodies": robot.body_names,
        "positions": cpu(origins).tolist(),
        "stiffness": cpu(view.get_dof_stiffnesses())[0].tolist(),
        "damping": cpu(view.get_dof_dampings())[0].tolist(),
        "source": str(src),
        "asset": cfg.scene.green_block.spawn.usd_path,
    }
    import omni.usd

    stage = omni.usd.get_context().get_stage()
    readback_attrs = {}
    for prefix, nodepath, api in [
        ("robot", "/World/envs/env_0/Robot", "physxArticulation:solver"),
        ("green", "/World/envs/env_0/Scene/green_block", "physxRigidBody:solver"),
        ("blue", "/World/envs/env_0/Scene/blue_block", "physxRigidBody:solver"),
        ("red", "/World/envs/env_0/Scene/red_block", "physxRigidBody:solver"),
        ("box", "/World/envs/env_0/Scene/storage_box", "physxRigidBody:solver"),
    ]:
        prim = stage.GetPrimAtPath(nodepath)
        if prim:
            for k in ("PositionIterationCount", "VelocityIterationCount"):
                att = prim.GetAttribute(api + k)
                if att:
                    readback_attrs[prefix + k] = int(att.Get())
    scene = stage.GetPrimAtPath("/physicsScene")
    for k in (
        "solverType",
        "enableExternalForcesEveryIteration",
        "minPositionIterationCount",
        "maxPositionIterationCount",
        "minVelocityIterationCount",
        "maxVelocityIterationCount",
    ):
        att = scene.GetAttribute("physxScene:" + k)
        if att:
            readback_attrs[k] = att.Get()
    meta.update(
        usd=readback_attrs,
        seed=17,
        recording_seed=seed,
        experiment=args.run,
        original_task_ref="9e322bd",
        joints=robot.joint_names,
    )
    print("SOLVER", readback_attrs, flush=True)
    assert (
        readback_attrs["robotPositionIterationCount"] == 8
        and readback_attrs["robotVelocityIterationCount"] == 0
    )
    for key in ["green", "blue", "red"]:
        assert (
            readback_attrs[key + "PositionIterationCount"] == 16
            and readback_attrs[key + "VelocityIterationCount"] == 1
        )
    assert (
        readback_attrs["minPositionIterationCount"],
        readback_attrs["maxPositionIterationCount"],
        readback_attrs["minVelocityIterationCount"],
        readback_attrs["maxVelocityIterationCount"],
    ) == (1, 255, 0, 255)
    assert (
        readback_attrs["solverType"] == "TGS"
        and not readback_attrs["enableExternalForcesEveryIteration"]
    )
    assert meta["stiffness"][:7] == [80] * 7 and meta["damping"][:7] == [4] * 7
    np.testing.assert_array_equal(cpu(view.get_dof_dampings())[:, :7], 4.0)
    np.testing.assert_array_equal(cpu(view.get_dof_stiffnesses())[:, :7], 80.0)
    print("META", meta, flush=True)
    (dest / "manifest.json").write_text(json.dumps(meta, indent=2))
    channels = ["q", "v", "hand", "obj", "pf", "bf", "net", "vt", "qt", "cc"]
    saved = []
    for batch in range(batches):
        group = slice(batch * n, (batch + 1) * n)
        entries = cases[group]
        initial, pre_q, cmd = initial_states[group], joints[group], commands[:, group]
        pre_v = np.zeros_like(pre_q)
        t0 = time.perf_counter()
        for k, key in enumerate(names):
            body = env.scene[key]
            body.data.default_root_state[:, :7] = ten(initial[:, k])
            body.data.default_root_state[:, 7:] = 0
        robot.data.default_joint_pos[:] = ten(pre_q)
        robot.data.default_joint_vel[:] = ten(pre_v)
        ranges.clear()
        for key in names[:3]:
            ranges[key] = {a: (0.0, 0.0) for a in "xyz"}
        env.reset(seed=seed + batch)
        # Replay original positions after reset in case task placement overrides defaults.
        for k, key in enumerate(names):
            body = env.scene[key]
            pose = ten(initial[:, k]).clone()
            pose[:, :3] += origins
            body.write_root_pose_to_sim(pose)
            body.write_root_velocity_to_sim(ten(np.zeros((n, 6))))
        robot.write_joint_state_to_sim(ten(pre_q), ten(pre_v))
        robot.set_joint_position_target(ten(pre_q))
        robot.set_joint_velocity_target(ten(pre_v))
        env.scene.write_data_to_sim()
        env.sim.forward()
        for j in range(5):
            env.sim.render()
        env.obs_buf = env.observation_manager.compute()
        np.testing.assert_allclose(cpu(objects()), initial, atol=5e-6)
        np.testing.assert_allclose(cpu(robot.data.joint_pos), pre_q, atol=1e-6)
        frames = []
        for step, c in enumerate(ten(cmd)):
            _, _, done, timeout, _ = env.step(c)
            assert not (done.any() or timeout.any())
            frames.append(readback())
            if step % 100 == 0:
                ds._wait_image_writer()
            if step % 100 == 0:
                print(
                    "PROGRESS",
                    batch,
                    step,
                    round(time.perf_counter() - t0, 1),
                    flush=True,
                )
        z = {k: cpu(torch.stack(v)) for k, v in zip(channels, zip(*frames))}
        assert all(np.isfinite(v).all() for v in z.values())
        np.testing.assert_array_equal(z["qt"][:, :, :7], cmd[:, :, :7])
        path = dest / f"trace{batch}.npz"
        np.savez(
            path,
            **z,
            cmd=cmd,
            initial=initial,
            pre_q=pre_q,
            pre_v=pre_v,
            settled=z["obj"][9],
        )
        results = score(path)
        ds._wait_image_writer()
        mask = torch.tensor([bool(x["passed"]) for x in results], device=env.device)
        for e, r in zip(entries, results):
            saved.append({"source": e, "actual": r})
        (dest / "attempts.json").write_text(
            json.dumps(saved, default=lambda v: v.item(), indent=2)
        )
        env.termination_manager.set_term_cfg(
            "success", TerminationTermCfg(func=lambda env, mask=mask: mask)
        )
        env.termination_manager.compute()
        env.reset()
        env.termination_manager.set_term_cfg(
            "success",
            TerminationTermCfg(
                func=lambda env: torch.zeros(
                    env.num_envs, dtype=torch.bool, device=env.device
                )
            ),
        )
        print(
            "EXPORTED",
            env.recorder_manager.exported_successful_episode_count,
            round(time.perf_counter() - t0, 1),
            flush=True,
        )
        del z, frames
    ds.stop_image_writer()
    env.recorder_manager.finalize()
    (dest / "complete.txt").write_text("OK")
    print("CAPTURE COMPLETE", flush=True)


try:
    import torch

    with torch.inference_mode():
        main()
finally:
    if env is not None:
        env.close()
    app.close()
