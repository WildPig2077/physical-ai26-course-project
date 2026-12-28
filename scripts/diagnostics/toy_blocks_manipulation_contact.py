"""Capture a fixed eight-action trajectory and replay it on both Toy Blocks assets."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

BLOCKS = ("green_block", "blue_block", "red_block")
OBJECTS = (*BLOCKS, "storage_box")
FINGERS = ("panda_leftfinger", "panda_rightfinger")
TASKS = {
    "original": "HCIS-ToyBlocksCollection-SingleArm-v0",
    "compound": "HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0",
}


def reference_commands(block):
    from continuous_motion import signals

    directory = Path(signals.__file__).parent
    action, _ = signals.reference(BLOCKS.index(block), "flow", "grip-flow")
    commands = []
    for step, row in enumerate(action):
        if step < signals.CLOSE:
            phase = "approach"
        elif row[7] < 0:
            phase = "grasp_and_carry"
        else:
            phase = "release_and_settle"
        commands.append({"phase": phase, "action": row.tolist()})
    return commands, {
        name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
        for name in ("signals.py", "reference.json")
    }


def set_reference_layout(env, cfg):
    ranges = env.event_manager.get_term_cfg("domain_randomize_0").params["pose_ranges"]
    for name, (x, y) in zip(BLOCKS, ((3.227, 0.902), (3.414, 0.751), (3.518, 0.852)), strict=True):
        x0, y0, _ = getattr(cfg.scene, name).init_state.pos
        ranges[name] = {"x": (x - x0, x - x0), "y": (y - y0, y - y0), "z": (0.0, 0.0)}


def initialize_replay(env, state):
    import torch

    robot = env.scene["robot"]
    positions = torch.tensor([state["joint_position_rad_m"]], device=env.device)
    velocities = torch.tensor([state["joint_velocity_rad_m_s"]], device=env.device)
    robot.write_joint_state_to_sim(positions, velocities)
    robot.set_joint_position_target(positions)
    robot.set_joint_velocity_target(torch.zeros_like(velocities))
    for name, value in state["object_state_xyz_wxyz_lin_ang"].items():
        env.scene[name].write_root_state_to_sim(torch.tensor([value], device=env.device))
    env.scene.write_data_to_sim()


def asset_parameters(env):
    import omni.usd
    from pxr import Usd, UsdPhysics

    stage = omni.usd.get_context().get_stage()
    parameters = {}
    for name in OBJECTS:
        asset = env.scene[name]
        view = asset.root_physx_view
        prim = stage.GetPrimAtPath(view.prim_paths[0])
        path = Path(asset.cfg.spawn.usd_path)
        parameters[name] = {
            "asset": str(path),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "colliders": [
                {"path": str(child.GetPath()), "type": child.GetTypeName(),
                 "approximation": UsdPhysics.MeshCollisionAPI(child).GetApproximationAttr().Get()}
                for child in Usd.PrimRange(prim) if child.HasAPI(UsdPhysics.CollisionAPI)
            ],
            "mass_kg": view.get_masses()[0].tolist(),
            "com_pose_xyz_xyzw": view.get_coms()[0].tolist(),
            "inertia_kg_m2": view.get_inertias()[0].tolist(),
            "materials": view.get_material_properties()[0].tolist(),
            "contact_offset_m": view.get_contact_offsets()[0].tolist(),
        }
    return parameters


def tracked_state(env):
    robot = env.scene["robot"].data
    return {
        "joint_position_rad_m": robot.joint_pos[0].tolist(),
        "joint_velocity_rad_m_s": robot.joint_vel[0].tolist(),
        "object_state_xyz_wxyz_lin_ang": {
            name: env.scene[name].data.root_state_w[0].tolist() for name in OBJECTS
        },
    }


def contact_rows(view, labels, dt):
    forces, points, normals, separation, counts, starts = view.get_contact_data(dt=dt)
    rows = {}
    for label, count, start in zip(labels, counts[0].tolist(), starts[0].tolist(), strict=True):
        if count:
            window = slice(start, start + count)
            rows[label] = {
                "position_world_m": points[window].tolist(),
                "normal": normals[window].tolist(),
                "normal_force_N": forces[window].reshape(-1).tolist(),
                "separation_m": separation[window].reshape(-1).tolist(),
            }
    return rows


def replay(env, commands, output, cameras, image_every, app):
    import torch
    from PIL import Image
    from simulator.tasks.toy_blocks_collection.success import blocks_in_box

    robot = env.scene["robot"]
    links = (robot.body_names.index("panda_hand"), *(robot.body_names.index(name) for name in FINGERS))
    physics = env.sim.physics_sim_view
    paths = {name: env.scene[name].root_physx_view.prim_paths[0] for name in OBJECTS}
    paths.update({name: f"/World/envs/env_0/Robot/{name}" for name in FINGERS})
    sensors = {}
    for name in BLOCKS:
        labels = [part for part in paths if part != name]
        view = physics.create_rigid_contact_view(
            paths[name], filter_patterns=[paths[label] for label in labels], max_contact_data_count=4096,
        )
        if (view.sensor_count, view.filter_count) != (1, len(labels)):
            raise RuntimeError(f"Contact view does not match the expected pairs for {name}")
        sensors[name] = view, labels

    first_inside = dict.fromkeys(BLOCKS)
    first_bilateral_contact = dict.fromkeys(BLOCKS)
    inside_at_end = dict.fromkeys(BLOCKS)
    previous_phase = None
    with (output / "steps.jsonl").open("w", encoding="utf-8") as trace:
        for step, command in enumerate(commands, 1):
            if not app.is_running():
                raise RuntimeError(f"Isaac Sim closed before step {step}")
            phase, action = command["phase"], command["action"]
            _, _, terminated, truncated, _ = env.step(torch.tensor([action], device=env.device))
            if (terminated | truncated).any():
                raise RuntimeError(f"Unexpected reset at step {step}")
            contacts = {name: contact_rows(view, labels, env.physics_dt) for name, (view, labels) in sensors.items()}
            for name in BLOCKS:
                inside_at_end[name] = bool(blocks_in_box(env, (name,), "storage_box")[0])
                if inside_at_end[name] and first_inside[name] is None:
                    first_inside[name] = step
                if first_bilateral_contact[name] is None and all(finger in contacts[name] for finger in FINGERS):
                    first_bilateral_contact[name] = step
            frames = {}
            if cameras and (phase != previous_phase or step % image_every == 0 or step == len(commands)):
                for name in ("front", "wrist"):
                    camera = env.scene[name]
                    frame = camera.data.output["rgb"][0].cpu().numpy()
                    file = f"{step:04d}-{name}.png"
                    Image.fromarray(frame[:, :, :3]).save(output / file)
                    frames[name] = {"path": file, "camera_frame": int(camera.frame[0])}
            trace.write(json.dumps({
                "step": step, "phase": phase, "action": action, **tracked_state(env),
                "hand_and_finger_pose_xyz_wxyz": robot.data.body_link_pose_w[0, list(links)].tolist(),
                "contacts": contacts, "inside": inside_at_end, "images": frames,
            }, allow_nan=False) + "\n")
            previous_phase = phase
    return {
        "steps": step, "first_bilateral_contact_step": first_bilateral_contact,
        "first_box_membership_step": first_inside, "inside_at_last_step": inside_at_end,
    }


def run(args, app, command_file):
    import gymnasium as gym
    import isaaclab
    import isaacsim
    from isaaclab_tasks.utils import parse_env_cfg
    import numpy as np
    import simulator
    import simulator.tasks  # noqa: F401
    import torch

    task = TASKS[args.variant]
    cfg = parse_env_cfg(task, device=args.device, num_envs=1)
    cfg.use_joint_position_actions()
    cfg.scene.robot.spawn.activate_contact_sensors = True
    for name in OBJECTS:
        getattr(cfg.scene, name).spawn.activate_contact_sensors = True
    cfg.seed = args.seed
    cfg.recorders = None
    cfg.terminations.success = cfg.terminations.time_out = None
    cfg.observations.policy.front = cfg.observations.policy.wrist = None
    if not args.enable_cameras:
        cfg.scene.front = cfg.scene.wrist = None

    env = gym.make(task, cfg=cfg).unwrapped
    try:
        with torch.inference_mode():
            if args.mode == "capture":
                set_reference_layout(env, cfg)
            env.reset(seed=args.seed)
            if env.action_manager.total_action_dim != 8 or not np.isclose(env.step_dt, 1 / 60) or not np.isclose(
                env.step_dt, env.physics_dt
            ):
                raise RuntimeError("Expected seven absolute joint targets and gripper at 60 Hz")
            if args.mode == "capture":
                commands, hashes = reference_commands(args.block)
                robot = env.scene["robot"]
                warm = torch.cat((robot.data.default_joint_pos[:, :7], torch.ones((1, 1), device=env.device)), dim=1)
                for _ in range(44):
                    env.step(warm)
                initial = tracked_state(env)
                initial["joint_position_rad_m"] = commands[0]["action"][:7] + [0.04, 0.04]
                initial["joint_velocity_rad_m_s"] = [0.0] * 9
                (args.output / "commands.json").write_text(json.dumps({
                    "step_dt_s": env.step_dt, "seed": args.seed, "initial": initial, "commands": commands,
                    "reference_sha256": hashes, "block": args.block,
                }), encoding="utf-8")
                print(f"Captured initial state and {len(commands)} fixed commands", flush=True)
                return

            if command_file["seed"] != args.seed or not np.isclose(command_file["step_dt_s"], env.step_dt):
                raise ValueError("Replay seed or time step differs from capture")
            initialize_replay(env, command_file["initial"])
            initial = tracked_state(env)
            recorded = command_file["initial"]
            for key in ("joint_position_rad_m", "joint_velocity_rad_m_s"):
                np.testing.assert_allclose(initial[key], recorded[key], atol=2e-5, rtol=0, err_msg=key)
            for name in OBJECTS:
                key = "object_state_xyz_wxyz_lin_ang"
                np.testing.assert_allclose(initial[key][name], recorded[key][name], atol=2e-5, rtol=0, err_msg=name)
            metadata = {
                "task": task, "seed": args.seed, "step_dt_s": env.step_dt, "initial": initial,
                "python": sys.executable, "simulator": simulator.__file__, "isaaclab": isaaclab.__file__,
                "isaacsim": isaacsim.__file__, "source": str(Path(__file__).resolve()),
                "commands_sha256": hashlib.sha256(args.commands.read_bytes()).hexdigest(),
                "parameters": asset_parameters(env),
            }
            (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            summary = replay(env, command_file["commands"], args.output, args.enable_cameras, args.image_every, app)
            (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
            print(json.dumps(summary), flush=True)
    finally:
        env.close()


def compare_runs(argv):
    from math import dist

    parser = argparse.ArgumentParser(description="Find the first measured differences in paired T019 replays")
    parser.add_argument("original", type=Path)
    parser.add_argument("compound", type=Path)
    args = parser.parse_args(argv)
    original = json.loads((args.original / "metadata.json").read_text(encoding="utf-8"))
    compound = json.loads((args.compound / "metadata.json").read_text(encoding="utf-8"))
    if (
        original["task"] != TASKS["original"] or compound["task"] != TASKS["compound"]
        or original["commands_sha256"] != compound["commands_sha256"]
        or original["step_dt_s"] != compound["step_dt_s"]
        or original["seed"] != compound["seed"]
    ):
        parser.error("Expected the original and compound replays of the same commands, seed and time step")
    summaries = [
        json.loads((path / "summary.json").read_text(encoding="utf-8"))
        for path in (args.original, args.compound)
    ]
    differences = {name: {} for name in BLOCKS}
    step = 0
    with (args.original / "steps.jsonl").open(encoding="utf-8") as left, (
        args.compound / "steps.jsonl"
    ).open(encoding="utf-8") as right:
        rows = zip(map(json.loads, left), map(json.loads, right), strict=True)
        for step, (a, b) in enumerate(rows, 1):
            if (a["step"], a["phase"], a["action"]) != (step, b["phase"], b["action"]) or b["step"] != step:
                raise ValueError(f"Replays differ in step, phase or command at step {a['step']}")
            for name, fields in differences.items():
                instant = {"step": a["step"], "phase": a["phase"]}
                pairs = [sorted(row["contacts"][name]) for row in (a, b)]
                if "first_contact_pair_difference" not in fields and pairs[0] != pairs[1]:
                    fields["first_contact_pair_difference"] = {**instant, "original": pairs[0], "compound": pairs[1]}
                if "first_box_membership_difference" not in fields and a["inside"][name] != b["inside"][name]:
                    fields["first_box_membership_difference"] = instant
                # This reporting threshold helps locate evidence. Acceptance still uses the contact geometry.
                offset_mm = 1000 * dist(*(row["object_state_xyz_wxyz_lin_ang"][name][:3] for row in (a, b)))
                if "first_position_difference_over_1_mm" not in fields and offset_mm > 1:
                    fields["first_position_difference_over_1_mm"] = {**instant, "distance_mm": offset_mm}
    if any(summary["steps"] != step for summary in summaries):
        raise ValueError("Replay traces do not cover their full step counts")
    print(json.dumps(differences, indent=2))


def main():
    if sys.argv[1:2] == ["compare"]:
        compare_runs(sys.argv[2:])
        return

    from isaaclab.app import AppLauncher

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "replay"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--variant", choices=TASKS, default="original")
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--block", choices=BLOCKS, default="green_block")
    parser.add_argument("--image-every", type=int, default=60, help="Save both camera images every N steps and on phase changes")
    parser.add_argument("--commands", type=Path)
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if args.mode == "capture" and (args.commands or args.variant != "original"):
        parser.error("Capture requires the original asset and no input commands")
    if args.mode == "replay" and args.commands is None:
        parser.error("Replay requires --commands from a capture")
    if args.image_every < 1:
        parser.error("--image-every must be positive")
    command_file = json.loads(args.commands.read_text(encoding="utf-8")) if args.commands else None
    if command_file is not None:
        import math

        if not command_file["commands"] or any(
            len(row["action"]) != 8 or not all(map(math.isfinite, row["action"])) or row["action"][7] not in (-1, 1)
            for row in command_file["commands"]
        ):
            parser.error("Commands must contain seven finite joint targets and a binary gripper action")
    args.output.mkdir(parents=True, exist_ok=False)
    launcher = AppLauncher(args)
    try:
        run(args, launcher.app, command_file)
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    launcher.app.close()


if __name__ == "__main__":
    main()
