"""One 21-case RGB development diagnostic. Fixed selection, no fallback or resampling."""
from __future__ import annotations

import argparse
from itertools import groupby
from pathlib import Path
import traceback

from scripts.diagnostics import house_xy_yaw_rollout as run
from scripts.diagnostics import house_yaw_gap_select as selection
from scripts.diagnostics.house_yaw_commands import plan

PIN = "cd587dee079e044f89d604a4d172b76ae08f81a771c4a36ada547e9fb3ab1e4f"


def designs(path):
    rows = selection.select()
    if run.replay.digest(path) != PIN or path.read_bytes() != selection.encode(rows):
        raise ValueError("Changed gap selection")
    return [(seed, [r["index"] for r in group]) for seed, group in groupby(rows, key=lambda r: r["seed"])]


def main():
    from isaaclab.app import AppLauncher

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if not args.enable_cameras or not args.headless:
        parser.error("Require --enable_cameras --headless")
    groups = designs(args.selection)
    if run.replay.digest(args.model_dir/"model.npz") != run.FROZEN[4][0]:
        raise ValueError("Expected frozen v4")
    model = run.student.VisualIL(args.model_dir, expected_version=4).model
    base = args.out_dir
    base.mkdir(parents=True)
    sources = [Path(__file__), Path(selection.__file__), Path(selection.cov.__file__)]
    run.replay.write_json(base/"selection.json", dict(
        selection_sha256=PIN, groups=groups, mode="rgb", rankable=False,
        sources={p.name: run.replay.digest(p) for p in sources}))
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success

        cfg = parse_env_cfg(run.paired.TASK, device=args.device, num_envs=1)
        cfg.seed = groups[0][0]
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
            for seed, indices in groups:
                print("PILOT", seed, indices, flush=True)
                folder = base/str(seed)
                folder.mkdir()
                batch = argparse.Namespace(out_dir=folder, mode="rgb", model_dir=args.model_dir,
                                           pilot_seed=seed, indices=indices)
                # Original 5-step reset, first RGB, v4 planner, 60 Hz control and scoring.
                run.evaluate(env, batch, startup, success, plan, model)
        finally:
            env.close()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
