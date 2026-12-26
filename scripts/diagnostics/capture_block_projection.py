"""Reacquire the four post-step #35 calibration views in an Isaac Sim environment."""

import argparse
import json
import math
import traceback
from pathlib import Path

from isaaclab.app import AppLauncher


TASK = "HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0"
BLOCKS = ("green_block", "blue_block", "red_block")
CASES = {
    "table": ((3.227, .902), (3.414, .751), (3.518, .852)),
    "yaw": ((3.260, .915), (3.433, .762), (3.512, .863)),
}
INSTANCE = "instance_id_segmentation_fast"


def acquire(env, out):
    import numpy as np
    import torch
    from isaaclab.utils.math import quat_from_euler_xyz, quat_mul
    from PIL import Image

    def array(value):
        return value.detach().cpu().numpy().copy()

    def pose(body):
        return np.r_[array(body.data.root_pos_w[0]), array(body.data.root_quat_w[0])]

    if torch.count_nonzero(env.scene.env_origins) or not math.isclose(env.step_dt, 1 / 60):
        raise ValueError("Expected one environment at the origin and 60 Hz control")
    ranges = env.event_manager.get_term_cfg("domain_randomize_0").params["pose_ranges"]
    robot = env.scene["robot"]
    for tag, xy in CASES.items():
        for name, (x, y) in zip(BLOCKS, xy):
            x0, y0, _ = getattr(env.cfg.scene, name).init_state.pos
            ranges[name] = {"x": (x - x0,) * 2, "y": (y - y0,) * 2, "z": (0., 0.)}
        env.reset(seed=17)
        if tag == "yaw":
            for name, angle in zip(BLOCKS, (28, -31, 38)):
                body = env.scene[name]
                start = body.data.root_state_w[:, :7].clone()
                zero = torch.zeros(1, device=start.device)
                delta = quat_from_euler_xyz(zero, zero, zero + math.radians(angle))
                start[:, 3:] = quat_mul(delta, start[:, 3:])
                body.write_root_pose_to_sim(start)

        home = robot.data.default_joint_pos.clone()
        for step in range(1, 127):
            q = home.clone()
            weight = np.clip((step - 44) / 24, 0., 1.)
            q[0, 5] += math.radians(15) * weight
            q[0, 6] += math.radians(12) * weight
            obs, _, terminated, truncated, _ = env.step(torch.cat([q[:, :7], torch.ones_like(q[:, :1])], dim=1))
            if terminated.any() or truncated.any():
                raise RuntimeError(f"Unexpected reset at {tag} step {step}")
            # Read both sensors each step, including when the last frame is reused.
            objects = np.array([pose(env.scene[n]) for n in (*BLOCKS, "storage_box")])
            for camera in ("front", "wrist"):
                sensor = env.scene[camera]
                data = sensor.data
                if step != 126:
                    continue
                rgb = array(data.output["rgb"][0])[:, :, :3]
                np.testing.assert_array_equal(rgb, array(obs["policy"][camera][0])[:, :, :3])
                labels = data.info[INSTANCE]
                labels = labels.get("idToLabels", labels)
                stem = out / f"{tag}-{step:03}-{camera}"
                Image.fromarray(rgb).save(stem.with_suffix(".png"))
                stem.with_suffix(".json").write_text(json.dumps(labels, default=str), encoding="utf8")
                np.savez_compressed(
                    stem.with_suffix(".npz"), mask=array(data.output[INSTANCE][0]).squeeze(),
                    z=array(data.output["distance_to_image_plane"][0]).squeeze(),
                    K=array(data.intrinsic_matrices[0]),
                    pose=np.r_[array(data.pos_w[0]), array(data.quat_w_ros[0])],
                    obj=objects, step=step, frame=int(sensor.frame[0].item()),
                    stamp=float(sensor._timestamp_last_update[0].item()),
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    args.enable_cameras = True
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    launcher = AppLauncher(args)
    try:
        import gymnasium as gym
        import torch
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg

        cfg = parse_env_cfg(TASK, device=args.device, num_envs=1)
        cfg.use_joint_position_actions()
        cfg.seed = 17
        cfg.recorders = None
        cfg.terminations.success = cfg.terminations.time_out = None
        cfg.num_rerenders_on_reset = 5
        for camera in (cfg.scene.front, cfg.scene.wrist):
            camera.update_latest_camera_pose = True
            camera.data_types = ["rgb", "distance_to_image_plane", INSTANCE]
            camera.colorize_instance_id_segmentation = False
        cfg.events.domain_randomize_1.params.update(intensity_range=(5000., 5000.), color_temperature_range=(5600., 5600.))
        cfg.events.domain_randomize_2.params["weights"] = {"name": 1., "color": 0.}
        env = gym.make(TASK, cfg=cfg).unwrapped
        try:
            with torch.inference_mode():
                acquire(env, out)
            print(f"Completed 4 views in {out}", flush=True)
        finally:
            env.close()
    except Exception:
        # Some Kit builds terminate the process during close, before Python reports errors.
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
