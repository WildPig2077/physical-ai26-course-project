"""T017 preflight. Run demo, roll, then compare with the same --output directory.

Use a fresh root per camera setting. Both captures require the simulator environment.
The forced exports are synthetic diagnostic fixtures, never successful demonstrations.
J2 = -26 degrees is a diagnostic start only. Camera pose updates are enabled on both sides.
The pre-action RGB and sensor buffers may refer to different scenes after reset.
Check summary.json reset markers before using the update_step mapping for projection.
"""
import argparse
import ast
import json
import math
import os
from pathlib import Path
import runpy
import sys
import traceback
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
TASK = "HCIS-ToyBlocksCollection-SingleArm-v0"
CAMS = ("front", "wrist")
BLOCKS = ("green_block", "blue_block", "red_block")
EPISODES, STEPS, SKIP = 3, 120, 5


def commands():
    import numpy as np

    a = np.zeros((EPISODES, STEPS, 8), np.float32)
    a[:, :, :7] = [0, math.radians(-26), 0, -3 * math.pi / 4, 0, math.pi / 2, math.pi / 4]
    phase = np.clip((np.arange(STEPS) + 1 - 10) / 20, 0, 1)
    a[:, :, 0] = .12 * (1 - np.cos(np.pi * phase))
    a[:, :, 7] = 1
    for j in range(EPISODES):
        # Exercise both phases of the default two-step camera cadence.
        a[j, 60 + j % 2:88 + j % 2, 7] = -1
    return a


def rollout_functions():
    """Use the checked-out pre-policy path without launching another Kit or loading IL."""
    import numpy as np
    from isaaclab.sensors import Camera

    path = ROOT / "scripts/rollout.py"
    tree = ast.parse(path.read_text(encoding="utf8"))
    names = {"_build_raw_observation", "preprocess_obs_dict", "get_camera_infos"}
    funcs = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in names]
    if len(funcs) != len(names) or {n.name for n in funcs} != names:
        raise RuntimeError("Recheck rollout.py observation interface")
    namespace = dict(np=np, Camera=Camera, ManagerBasedRLEnv=object, Any=Any)
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(path), "exec"), namespace)
    return SimpleNamespace(**{k: namespace[k] for k in names})


def capture(out, demo, hz, device):
    out.mkdir(parents=True, exist_ok=False)
    os.chdir(out)
    sys.path.insert(0, str(ROOT / "packages/simulator/src"))
    os.environ.update(HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_OFFLINE="1", HF_DATASETS_OFFLINE="1",
                      HF_LEROBOT_HOME=str(out / "lr"), HF_HOME=str(out / "hf"))
    # Reuse the actual generator's CLI, AppLauncher and recorder configuration.
    sys.argv = [str(ROOT / "scripts/datagen/generate.py"), "--task", TASK, "--seed", "17",
                "--device", device, "--num_envs", "1", "--num_demos", str(EPISODES),
                "--headless", "--enable_cameras"]
    if sys.platform == "win32":
        sys.argv += ["--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"]
    if demo:
        sys.argv += ["--record", "--use_lerobot_recorder", "--lerobot_dataset_repo_id", "local/timing17"]
    gen = runpy.run_path(sys.argv[0], run_name="timing_generator")
    app = gen["simulation_app"]
    env = None
    try:
        import isaaclab
        import simulator
        import torch

        if not Path(simulator.__file__).resolve().is_relative_to(ROOT / "packages/simulator/src"):
            raise RuntimeError(f"Wrong simulator checkout: {simulator.__file__}")
        task = TASK
        if demo:
            cfg = gen["parse_env_cfg"](task, device=device, num_envs=1)
            cfg.use_teleop_device("keyboard")
            gen["_configure_env_cfg"](cfg, gen["args_cli"], False, str(out), "unused")
        else:
            public = runpy.run_path(str(ROOT / "eval/toy_blocks_collection_eval.py"), run_name="timing_eval")
            task = public["TASK_ID"]
            cfg = public["ToyBlocksCollectionEvalEnvCfg"]()
            cfg.sim.device = device
            cfg.scene.num_envs = 1
            cfg.use_joint_position_actions()
            cfg.num_rerenders_on_reset = 5  # scripts/rollout.py
            cfg.recorders = None
        cfg.seed = 17
        cfg.scene.robot.spawn.activate_contact_sensors = True
        for camera in (cfg.scene.front, cfg.scene.wrist):
            if hz == 60:
                camera.update_period = 1 / 60
            elif not math.isclose(camera.update_period, 1 / 30):
                raise ValueError("Recheck the original camera period")
            camera.update_latest_camera_pose = True  # track wrist on sensor updates, as in #35
        for name, pos in zip(BLOCKS, [(3.25, .95, .45), (3.4, .8, .45), (3.5, .9, .45)]):
            getattr(cfg.scene, name).init_state.pos = pos
        cfg.events.domain_randomize_1.params.update(intensity_range=(5000., 5000.),
                                                    color_temperature_range=(5600., 5600.))
        cfg.events.domain_randomize_2.params["weights"] = {"name": 1., "color": 0.}
        env = gen["gym"].make(task, cfg=cfg).unwrapped
        if demo:
            gen["_replace_recorder_manager"](env, cfg, gen["args_cli"])
            if hasattr(env, "initialize"):
                env.initialize()
        else:
            for _ in range(20):
                app.update()
        meta = dict(task=task, seed=cfg.seed, mode=out.name, dt=env.step_dt, camera_hz=hz,
                    reset_renders=cfg.num_rerenders_on_reset, python=sys.executable,
                    simulator=simulator.__file__, isaaclab=isaaclab.__file__, diagnostic_only=True,
                    cams={}, episodes=[], buf=[])
        with torch.inference_mode():
            record_trace(env, gen, demo, out, meta)
        (out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
        print("T017 capture complete", out, flush=True)
    except Exception:
        traceback.print_exc()
        raise
    finally:
        if env is not None:
            env.close()
        app.close(skip_cleanup=True)


def record_trace(env, gen, demo, out, meta):
    import numpy as np
    import torch
    from simulator import FRANKA_JOINT_NAMES
    from simulator.utils.scene_factors import light_values

    robot = env.scene["robot"]
    if robot.joint_names != FRANKA_JOINT_NAMES or env.cfg.decimation != 1 or not math.isclose(env.step_dt, 1 / 60):
        raise ValueError("Expected Franka joint order and 60 Hz control")
    if torch.count_nonzero(env.scene.env_origins):
        raise ValueError("Expected one environment at the origin")
    policy = None if demo else rollout_functions()
    a = commands()
    actions = torch.tensor(a, device=env.device)
    # Diagnostic clearance pose only. Keep the original reset events and renderer behavior.
    robot.data.default_joint_pos[0, 1] = float(a[0, 0, 1])
    meta.update(initial_j2_deg=-26, body_names=robot.body_names)
    views = [env.sim.physics_sim_view.create_rigid_contact_view(
        "/World/envs/env_0/Robot/" + name,
        filter_patterns=["/World/envs/env_0/Scene/" + b for b in BLOCKS])
        for name in robot.body_names]
    if any((v.sensor_count, v.filter_count) != (1, 3) for v in views):
        raise RuntimeError("Missing robot/block contact filter")
    forces = np.empty((EPISODES, STEPS, len(views), 4, 3))
    shape = (EPISODES, STEPS)
    images = np.lib.format.open_memmap(out / "rgb.npy", mode="w+", dtype=np.uint8,
                                       shape=(*shape, 2, 480, 640, 3))
    q = np.empty((*shape, 3, 9))  # pre, observation, post
    obj = np.empty((*shape, 2, 4, 7))  # pre/post, green-blue-red-box, world xyz + wxyz
    stamps = np.empty((*shape, 2, 2, 3))  # pre/post, front/wrist, frame + clock + last update
    pose = np.empty((*shape, 2, 2, 7))  # same axes, camera world xyz + ROS wxyz
    meta["joint_names"] = robot.joint_names

    def snapshot(side):
        for k, name in enumerate((*BLOCKS, "storage_box")):
            obj[j, i, side, k] = env.scene[name].data.root_state_w[0, :7].cpu().numpy()
        for k, name in enumerate(CAMS):
            s = env.scene[name]
            # Observe existing buffers without triggering an extra sensor update.
            stamps[j, i, side, k] = s.frame.item(), s._timestamp.item(), s._timestamp_last_update.item()
            pose[j, i, side, k] = torch.cat((s._data.pos_w[0], s._data.quat_w_ros[0])).cpu().numpy()

    if demo:
        manager = env.recorder_manager
        dataset = manager._dataset_file_handler._lerobot_dataset
        meta["dataset"] = str(Path(dataset.root).resolve().relative_to(out).as_posix())
        add_frame = manager._buffers.add_frame

        def capture_buffer(idx, frame):
            checks = {name: np.array_equal(frame["observation.images." + name], images[j, i, k])
                      for k, name in enumerate(CAMS)}
            meta["buf"].append([j, i + 1, checks])
            return add_frame(idx, frame)

        manager._buffers.add_frame = capture_buffer

    limit = gen["RateLimiter"](60)
    for j in range(EPISODES):
        ranges = env.event_manager.get_term_cfg("domain_randomize_0").params["pose_ranges"]
        for name, x in zip(BLOCKS, [.17 if j == 1 else -.10, 0., 0.]):
            ranges[name] = {"x": (x, x), "y": (0., 0.), "z": (0., 0.)}
        obs, _ = env.reset()
        if demo:
            gen["auto_terminate"](env, False)
        text = env.cfg.task_text(env, 0)
        meta["episodes"].append(dict(text=text, light=light_values(env.scene, "rect_light", [0])))
        if not j:
            for name in CAMS:
                s = env.scene[name]
                meta["cams"][name] = dict(shape=s.image_shape, period=s.cfg.update_period,
                                          K=s._data.intrinsic_matrices[0].tolist(),
                                          pos=s.cfg.offset.pos, rot=s.cfg.offset.rot,
                                          conv=s.cfg.offset.convention)
            if not demo:
                keys = list(policy.get_camera_infos(env, obs["policy"]))
                if sorted(keys) != list(CAMS):
                    raise ValueError(keys)
                proxy = SimpleNamespace(state_joint_names=FRANKA_JOINT_NAMES, camera_keys=keys)
        for i in range(STEPS):
            ob = obs["policy"]
            q[j, i, 0] = robot.data.joint_pos[0].cpu().numpy()
            if demo:
                q[j, i, 1] = ob["joint_pos"][0].cpu().numpy()
                for k, name in enumerate(CAMS):
                    images[j, i, k] = ob[name][0].cpu().numpy()
            else:
                raw = policy._build_raw_observation(proxy, policy.preprocess_obs_dict(ob, [text]), 0)
                q[j, i, 1] = [raw[key + ".pos"] for key in FRANKA_JOINT_NAMES]
                for k, name in enumerate(CAMS):
                    images[j, i, k] = raw[name]
            snapshot(0)
            obs, _, done, truncated, _ = env.step(actions[j, i:i + 1].clone())
            if done.any() or truncated.any():
                raise RuntimeError(f"Unexpected reset, episode {j}, step {i + 1}")
            q[j, i, 2] = robot.data.joint_pos[0].cpu().numpy()
            snapshot(1)
            net = torch.stack([v.get_net_contact_forces(dt=env.physics_dt).reshape(3) for v in views])
            blocks = torch.stack([v.get_contact_force_matrix(dt=env.physics_dt).reshape(3, 3) for v in views])
            forces[j, i, :, 0] = net.cpu().numpy()
            forces[j, i, :, 1:] = blocks.cpu().numpy()
            limit.sleep(env)
        if demo:
            gen["auto_terminate"](env, True)  # force diagnostic export only
        images.flush()
        print("Episode complete", j, flush=True)
    np.savez(out / "trace.npz", q=q, obj=obj, a=a, stamps=stamps, pose=pose,
             forces_N=forces)
    if demo:
        env.reset()
        manager.finalize()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("demo", "roll", "compare"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--camera-hz", type=int, choices=(30, 60))
    parser.add_argument("--device", default="cuda:0")
    args = parser.parse_args()
    out = args.output.resolve()
    if args.mode == "compare":
        if __package__:
            from .toy_blocks_observation_timing_compare import compare
        else:
            from toy_blocks_observation_timing_compare import compare
        compare(out, args.camera_hz)
    else:
        capture(out / args.mode, args.mode == "demo", args.camera_hz or 30, args.device)


if __name__ == "__main__":
    main()
