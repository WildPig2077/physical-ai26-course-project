"""Single-case rerun of D 9320-47. Never merge this with the original scores."""
from __future__ import annotations

import argparse
import traceback
from pathlib import Path

from scripts.diagnostics import house_xy_yaw_rollout as run
from scripts.diagnostics import house_yaw_fallback as retry


def manifest():
    files = [Path(__file__), Path(retry.__file__), Path(retry.original.__file__), Path(run.__file__)]
    return dict(scope="Separate 9320-47 fallback diagnostic", rankable=False,
                sources={p.name: run.replay.digest(p) for p in files})


def main():
    from isaaclab.app import AppLauncher

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("gt", "rgb", "contour"))
    parser.add_argument("--model-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if not args.enable_cameras or not args.headless:
        parser.error("Require --enable_cameras --headless")
    args.pilot_seed, args.indices = 9320, [47]
    if run.replay.digest(args.model_dir/"model.npz") != run.FROZEN[4][0]:
        raise ValueError("Expected the frozen V4 checkpoint")
    model = run.student.VisualIL(args.model_dir, expected_version=4).model
    args.out_dir.mkdir(parents=True)
    run.replay.write_json(args.out_dir/"fallback_manifest.json", manifest())
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success

        cfg = parse_env_cfg(run.paired.TASK, device=args.device, num_envs=1)
        cfg.seed = args.pilot_seed
        cfg.use_joint_position_actions()
        cfg.recorders = None
        cfg.terminations.success = cfg.terminations.time_out = None
        for name in (*run.replay.BLOCKS, "robot"):
            getattr(cfg.scene, name).spawn.activate_contact_sensors = True
        for name in run.evidence.CAMERAS:
            sensor = getattr(cfg.scene, name)
            sensor.update_latest_camera_pose = True
            sensor.data_types = [*sensor.data_types, run.reset.INSTANCE]
            sensor.colorize_instance_id_segmentation = False
        env = gym.make(run.paired.TASK, cfg=cfg).unwrapped
        try:
            run.evaluate(env, args, startup, success, retry.plan, model)
        finally:
            env.close()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
