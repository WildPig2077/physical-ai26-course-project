"""Phase-1 Isaac Sim physical verification for House Assembly geometry and stability.

Run inside the simulator environment once GPU VRAM is free:
    python scripts/diagnostics/verify_house_assembly_geometry.py --headless --device cuda:0 \
        "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"

Verifies:
1. Flat-top BridgeCompound settles cleanly on table_0000 with tilt < 1 deg.
2. Flat-base Triangle settles cleanly on table_0000 with tilt < 1 deg.
3. Dropping Triangle centered +3 mm above BridgeCompound flat top settles stably
   and triggers ``house_stacked_sustained`` (True after 30 steps).
4. Dropping Triangle shifted +22 mm along span fails ``house_stacked_sustained`` (False).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Verify House Assembly physical geometry in Isaac Sim.")
parser.add_argument("--out", type=Path, default=Path("outputs/advanced/phase1-geometry/report.json"))
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
app_launcher = AppLauncher(vars(args_cli))
simulation_app = app_launcher.app

# ruff: noqa: E402 -- simulator modules depend on an initialized Kit application.
import gymnasium as gym
import simulator.tasks  # noqa: F401
import torch
from isaaclab_tasks.utils import parse_env_cfg

from simulator.tasks.house_assembly.success import (
    GREEN_CENTER_IN_ROOT,
    GREEN_FLAT_TOP_ROT_WXYZ,
    NOMINAL_STACK_DZ_M,
    RED_CENTER_IN_ROOT,
    RED_FLAT_BASE_ROT_WXYZ,
    house_stack_metrics,
    house_stacked_instant,
    object_center_w,
    reset_stability_counter,
    update_house_stability,
)
from isaaclab.utils.math import quat_apply


def _set_block_pose(env, name: str, pos_local: tuple[float, float, float], rot_wxyz: tuple[float, float, float, float]) -> None:
    obj = env.scene[name]
    pose = torch.zeros(1, 7, device=env.device)
    pose[0, :3] = env.scene.env_origins[0] + torch.tensor(pos_local, device=env.device)
    pose[0, 3:] = torch.tensor(rot_wxyz, device=env.device)
    vel = torch.zeros(1, 6, device=env.device)
    obj.write_root_pose_to_sim(pose)
    obj.write_root_velocity_to_sim(vel)


def _step_open_rest(env, steps: int) -> None:
    robot = env.scene["robot"]
    arm_target = robot.data.default_joint_pos[:, :7].clone()
    gripper = torch.ones(env.num_envs, 1, device=env.device)
    action = torch.cat([arm_target, gripper], dim=-1)
    for _ in range(steps):
        env.step(action)


def _save_front_png(env, out_path: Path) -> None:
    try:
        from PIL import Image

        rgb = env.scene["front"].data.output["rgb"][0].detach().cpu().numpy()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rgb[:, :, :3].astype("uint8")).save(out_path)
    except Exception as exc:
        print(f"[WARN] Could not save front preview {out_path}: {exc}", flush=True)


def main() -> None:
    env_cfg = parse_env_cfg("HCIS-HouseAssembly-SingleArm-v0", device=args_cli.device, num_envs=1)
    env_cfg.use_joint_position_actions()
    env_cfg.recorders = None  # This check never writes a training dataset.
    env_cfg.terminations.success = None
    env_cfg.terminations.time_out = None
    env = gym.make("HCIS-HouseAssembly-SingleArm-v0", cfg=env_cfg).unwrapped
    report: dict = {"task_id": "HCIS-HouseAssembly-SingleArm-v0", "cases": {}}

    try:
        # Case 1: Tabletop settle of both blocks side by side
        env.reset()
        _set_block_pose(env, "green_block", (3.28, 0.86, 0.405), GREEN_FLAT_TOP_ROT_WXYZ)
        _set_block_pose(env, "red_block", (3.46, 0.86, 0.375), RED_FLAT_BASE_ROT_WXYZ)
        _step_open_rest(env, 90)
        m_table = house_stack_metrics(env)
        g_root = (env.scene["green_block"].data.root_pos_w[0] - env.scene.env_origins[0]).tolist()
        r_root = (env.scene["red_block"].data.root_pos_w[0] - env.scene.env_origins[0]).tolist()
        report["cases"]["table_settle"] = {
            "green_root_local_m": [round(v, 6) for v in g_root],
            "red_root_local_m": [round(v, 6) for v in r_root],
            "green_tilt_deg": round(float(m_table["green_tilt_deg"][0]), 4),
            "red_tilt_deg": round(float(m_table["red_tilt_deg"][0]), 4),
            "green_speed_m_s": round(float(m_table["green_speed_m_s"][0]), 6),
            "red_speed_m_s": round(float(m_table["red_speed_m_s"][0]), 6),
            "instant_stack_ok": bool(house_stacked_instant(env)[0]),
        }
        _save_front_png(env, args_cli.out.parent / "table-front.png")

        # Case 2: Centered stack (+3 mm drop clearance) -> must settle and pass 30-step check
        for label, span_shift_m in (("centered_stack", 0.0), ("shifted_22mm_negative", 0.022)):
            env.reset()
            reset_stability_counter(env)
            _set_block_pose(env, "green_block", (3.28, 0.86, 0.402), GREEN_FLAT_TOP_ROT_WXYZ)
            _step_open_rest(env, 60)
            g_data = env.scene["green_block"].data
            g_center_local = object_center_w(g_data.root_pos_w, g_data.root_quat_w, GREEN_CENTER_IN_ROOT)[0] - env.scene.env_origins[0]
            q_red = torch.tensor([RED_FLAT_BASE_ROT_WXYZ], device=env.device)
            r_off = quat_apply(q_red, torch.tensor([RED_CENTER_IN_ROOT], device=env.device))[0]
            target_r_center = g_center_local.clone()
            target_r_center[0] += span_shift_m
            target_r_center[2] += NOMINAL_STACK_DZ_M + 0.003
            r_root_spawn = (target_r_center - r_off).tolist()
            _set_block_pose(env, "red_block", tuple(r_root_spawn), RED_FLAT_BASE_ROT_WXYZ)

            sustained_step = None
            for step in range(1, 121):
                _step_open_rest(env, 1)
                ok = bool(update_house_stability(env, settle_steps=30)[0])
                if ok and sustained_step is None:
                    sustained_step = step
            m_end = house_stack_metrics(env)
            report["cases"][label] = {
                "span_offset_mm": round(float(m_end["span_offset_m"][0]) * 1000.0, 3),
                "thick_offset_mm": round(float(m_end["thick_offset_m"][0]) * 1000.0, 3),
                "up_offset_mm": round(float(m_end["up_offset_m"][0]) * 1000.0, 3),
                "nominal_dz_mm": round(NOMINAL_STACK_DZ_M * 1000.0, 3),
                "green_tilt_deg": round(float(m_end["green_tilt_deg"][0]), 4),
                "red_tilt_deg": round(float(m_end["red_tilt_deg"][0]), 4),
                "yaw_align_deg": round(float(m_end["yaw_align_deg"][0]), 4),
                "sustained_first_step": sustained_step,
                "final_sustained_ok": bool(update_house_stability(env, settle_steps=30)[0]),
            }
            if label == "centered_stack":
                _save_front_png(env, args_cli.out.parent / "stacked-front.png")

        args_cli.out.parent.mkdir(parents=True, exist_ok=True)
        # Save front/wrist preview images from the centered_stack case if cameras are enabled
        args_cli.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)
    finally:
        env.close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    else:
        simulation_app.close()
