"""Standalone Toy Blocks RMPflow diagnostics. Run in the Isaac Sim 5.1 environment."""

import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("green_block", "blue_block", "red_block", "storage_box")
# Object-frame offsets to the grasp centres measured from the original USDs (m).
BRIDGE = Rotation.from_euler("z", np.arctan2(0.3171777598, 0.9483661048))
CENTRES = (
    BRIDGE.apply([0.0165537885, 0.0007466400, 0.0018757188]),
    [0.0001524228, 0.0358360926, -0.0029998647],
    [-0.0072560818, -0.0082093568, 0.0001279399],
)
DROP = ((0, 0.078, 0.265), (0.01, 0.004, 0.265), (0, -0.074, 0.265))
INITIAL_DROP = ((-0.035, 0.065, 0.265), (0.035, 0, 0.265), (-0.025, -0.065, 0.265))


def rotation(pose):
    return Rotation.from_quat(np.roll(pose[3:], -1))


def grasp(obj, index):
    rot = rotation(obj)
    point = obj[:3] + rot.apply(CENTRES[index])
    point[2] = (0.484, 0.481, 0.481)[index]
    # Align the closing direction to the block, using gripper symmetry.
    basis = rot * BRIDGE if index == 0 else rot
    axis = basis.as_matrix()[:, index]
    yaw = np.arctan2(axis[1], axis[0]) - (0 if index == 1 else np.pi / 2)
    yaw = (yaw + np.pi / 2) % np.pi - np.pi / 2
    quat = Rotation.from_euler("xyz", [np.pi, 0, yaw]).as_quat()
    return np.r_[point, np.roll(quat, 1)]


def error(hand, goal):
    angle = (rotation(hand) * rotation(goal).inv()).magnitude()
    return np.linalg.norm(hand[:3] - goal[:3]) * 1000, np.rad2deg(angle)


class Wall:
    """Read-only cuboid interface for Lula. No extra rigid bodies in PhysX."""

    def __init__(self, lower, upper):
        self.lower = np.array(lower)
        self.upper = np.array(upper)

    def get_size(self):
        return 1.0

    def get_local_scale(self):
        return self.upper - self.lower

    def get_world_pose(self):
        return (self.upper + self.lower) / 2, np.array([1.0, 0.0, 0.0, 0.0])


class Trial:
    def __init__(self, env, public, args, config, sensors):
        import torch
        from isaacsim.robot_motion.motion_generation import RmpFlow

        self.env, self.public, self.args = env, public, args
        self.robot = env.scene["robot"]
        self.view = self.robot.root_physx_view
        self.sensors = sensors
        self.samples = []
        self.dt = env.step_dt
        self.action = torch.ones((1, 8), device=env.device)
        self.policy = RmpFlow(
            str(config / "rmpflow/robot_descriptor.yaml"),
            str(config / "lula_franka_gen.urdf"),
            str(config / "rmpflow/franka_rmpflow_common.yaml"),
            "panda_hand",
            0.00334,
        )
        base = self.bodies()[0]
        self.policy.set_robot_base_pose(base[:3], base[3:])
        if not args.blind:
            # Local rear wall, panel, lower rail. Full room AABB contains the robot.
            for box in (
                Wall([0.835, 0.150, 0.805], [11.896, 0.155, 2.305]),
                Wall([0.780, 0.150, 0.750], [11.951, 0.160, 0.805]),
                Wall([0.0, 0.0, 0.0], [12.101, 0.150, 2.980]),
            ):
                if not self.policy.add_cuboid(box, static=True):
                    raise RuntimeError("Failed to register wall with RMPflow")
        self.policy.update_world()

    def bodies(self):
        return self.robot.data.body_link_pose_w[0].cpu().numpy().astype(float)

    def objects(self):
        return np.array([self.env.scene[k].data.root_pose_w[0].cpu().numpy() for k in NAMES], dtype=float)

    def step(self, phase, goal=None, close=False):
        import torch

        if goal is None:
            qt = self.robot.data.default_joint_pos[0, :7].cpu().numpy()
            vt = np.zeros(7)
        else:
            self.policy.set_end_effector_target(goal[:3].copy(), goal[3:].copy())
            qt, vt = self.policy.compute_joint_targets(
                self.view.get_dof_positions()[0, :7].cpu().numpy().astype(float),
                self.view.get_dof_velocities()[0, :7].cpu().numpy().astype(float),
                np.empty(0),
                np.empty(0),
                self.dt,
            )
        if self.args.position_only:
            vt = np.zeros(7)
        if not np.isfinite(np.r_[qt, vt]).all():
            raise ValueError("Invalid RMPflow command")
        self.action[0, :7] = torch.as_tensor(qt, device=self.env.device)
        self.action[0, 7] = -1 if close else 1
        velocity = torch.as_tensor(vt, device=self.env.device, dtype=self.action.dtype)
        self.robot.set_joint_velocity_target(velocity[None], joint_ids=slice(0, 7))
        _, _, done, timeout, _ = self.env.step(self.action.clone())
        if done.any() or timeout.any():
            raise RuntimeError("Unexpected reset during trial")
        actual = (
            torch.stack(
                [self.view.get_dof_position_targets()[0, :7], self.view.get_dof_velocity_targets()[0, :7]]
            )
            .cpu()
            .numpy()
        )
        if not np.allclose(actual, [qt, vt], atol=1e-5):
            raise RuntimeError("Drive targets differ from the requested position or velocity")
        bodies = self.bodies()
        hand = bodies[self.robot.body_names.index("panda_hand")]
        contact = torch.cat([s.get_net_contact_forces(dt=self.dt).reshape(1, 3) for s in self.sensors])
        success = self.public.func(self.env, **self.public.params).item()
        self.samples.append(
            dict(
                phase=phase,
                goal=goal if goal is not None else np.zeros(7),
                bodies=bodies,
                objects=self.objects(),
                force=contact.cpu().numpy(),
                q=self.view.get_dof_positions()[0].cpu().numpy().copy(),
                targets=actual,
                success=success,
                error=error(hand, goal) if goal is not None else (np.nan, np.nan),
            )
        )
        return self.samples[-1]["error"]

    def pick(self):
        for _ in range(35):
            self.step("settle")
        initial = self.args.order == "012"
        for index in map(int, self.args.order):
            target = grasp(self.objects()[index], index)
            for carry in (False, True):
                if carry:
                    offsets = INITIAL_DROP if initial else DROP
                    target = np.r_[self.objects()[3, :3] + offsets[index], target[3:]]
                phase = NAMES[index] + ("_place" if carry else "_pick")
                stable = 0
                for _ in range(300 if initial else 475):
                    mm, deg = self.step(phase, target, carry)
                    stable = stable + 1 if mm < 5 and deg < 4 else 0
                    if stable >= (10 if initial else 12):
                        break
                else:
                    print(f"{phase} timed out at {mm:.1f} mm, {deg:.1f} deg", flush=True)
                for _ in range(28):
                    self.step(NAMES[index] + ("_open" if carry else "_close"), target, not carry)
        for _ in range(65):
            self.step("settled", target)

    def save(self):
        data = {k: np.array([row[k] for row in self.samples]) for k in self.samples[0]}
        force = np.linalg.norm(data["force"], axis=2)
        idx = self.robot.body_names.index("panda_link3")
        hits = np.flatnonzero(data["success"])
        n = len(force)
        if n * self.dt > 60 + 1e-6:
            raise RuntimeError("Task exceeded 60 seconds")
        summary = dict(
            steps=n,
            seconds=n * self.dt,
            contact_steps=int((force.max(1) > 0).sum()),
            peak_N=float(force.max()),
            elbow_steps=int((force[:, idx] > 0).sum()),
        )
        if self.args.mode == "pick":
            summary.update(
                first_success_s=float((hits[0] + 1) * self.dt) if hits.size else None,
                last_second_hits=int(data["success"][-60:].sum()),
                elbow_after_settle=int((force[35:, idx] > 0).sum()),
                box_shift_mm=float(
                    np.linalg.norm(data["objects"][-1, 3, :2] - data["objects"][34, 3, :2]) * 1000
                ),
            )
        else:
            mm, deg = data["error"].T
            summary.update(
                final_mm=float(mm[-1]),
                final_deg=float(deg[-1]),
                settled=bool(((mm[-30:] <= 5) & (deg[-30:] <= 3)).all()),
            )
        np.savez_compressed(
            self.args.output / "trace.npz",
            **data,
            body_names=self.robot.body_names,
            object_names=NAMES,
            dt=self.dt,
        )
        result = dict(
            mode=self.args.mode,
            seed=self.args.seed,
            blind=self.args.blind,
            position_only=self.args.position_only,
            order=self.args.order,
            **summary,
        )
        (self.args.output / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print("RESULT", result, flush=True)


def run(args):
    import gymnasium as gym
    import omni.kit.app
    import simulator.tasks  # noqa: F401
    import torch
    from isaaclab_tasks.utils import parse_env_cfg
    from isaacsim.core.utils.extensions import get_extension_path_from_name

    extension = "isaacsim.robot_motion.motion_generation"
    omni.kit.app.get_app().get_extension_manager().set_extension_enabled_immediate(extension, True)
    config = Path(get_extension_path_from_name(extension)) / "motion_policy_configs/franka"
    ev = runpy.run_path(str(ROOT / "eval/toy_blocks_collection_eval.py"))
    public = ev["EvalTerminationsCfg"]().success
    task = ev["TASK_ID"] if args.mode == "pick" else "HCIS-ToyBlocksCollection-SingleArm-v0"
    cfg = (
        ev["ToyBlocksCollectionEvalEnvCfg"]()
        if args.mode == "pick"
        else parse_env_cfg(task, device=args.device, num_envs=1)
    )
    cfg.scene.num_envs = 1
    cfg.sim.device = args.device
    cfg.use_joint_position_actions()
    cfg.seed = args.seed
    cfg.recorders = None
    cfg.scene.front = cfg.scene.wrist = None
    cfg.observations.policy.front = cfg.observations.policy.wrist = None
    cfg.scene.robot.spawn.activate_contact_sensors = True
    # Keep observing after the first success. Evaluate the original term manually.
    cfg.terminations.success = cfg.terminations.time_out = None
    env = gym.make(task, cfg=cfg).unwrapped
    try:
        robot = env.scene["robot"]
        if not np.allclose([env.physics_dt, env.step_dt], 1 / 60):
            raise ValueError("Expected one physical step per action at 60 Hz")
        sensors = [
            env.sim.physics_sim_view.create_rigid_contact_view(
                "/World/envs/env_0/Robot/" + body, filter_patterns=[]
            )
            for body in robot.body_names
        ]
        if not all(s.sensor_count == 1 for s in sensors):
            raise RuntimeError("Missing robot contact sensor")
        with torch.inference_mode():
            if args.mode != "pick":
                # Obtain the goal hand pose once via FK. Never command this joint vector.
                sign = 1 if args.mode == "forward" else -1
                robot.data.default_joint_pos[0, 0] = float(np.deg2rad(sign * 17))
                robot.data.default_joint_pos[0, 1] = float(np.deg2rad(-35))
                env.reset(seed=args.seed)
                goal = (
                    robot.data.body_link_pose_w[0, robot.body_names.index("panda_hand")]
                    .cpu()
                    .numpy()
                    .astype(float)
                )
                robot.data.default_joint_pos[0, 0] *= -1
            env.reset(seed=args.seed)
            trial = Trial(env, public, args, config, sensors)
            if args.mode == "pick":
                trial.pick()
            else:
                for _ in range(1500 if args.position_only else 480):
                    trial.step(args.mode, goal)
            trial.save()
    finally:
        env.close()


def main():
    from isaaclab.app import AppLauncher

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("forward", "reverse", "pick"), required=True)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--output", type=Path, required=True, help="New directory for this trial")
    parser.add_argument(
        "--order",
        choices=("102", "210", "012"),
        default="102",
        help="Pick preset, green=0 blue=1 red=2. 012 also uses the initial timing and drop offsets.",
    )
    parser.add_argument("--blind", action="store_true", help="Keep physical walls hidden only from RMPflow")
    parser.add_argument("--position-only", action="store_true", help="Send zero velocity targets")
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    launcher = AppLauncher(args)
    try:
        run(args)
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
