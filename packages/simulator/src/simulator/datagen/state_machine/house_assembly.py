"""Scripted Franka state machine for the Advanced Level House Assembly task.

Picks up ``red_block`` (Triangle roof) and stacks it centered and aligned on
the flat top of ``green_block`` (BridgeCompound base), then releases gently,
retreats vertically, and holds so the five-condition sustained stability check
can confirm a non-collapsing stack.
"""

from __future__ import annotations

import math

import torch
from isaaclab.utils.math import (
    axis_angle_from_quat,
    matrix_from_quat,
    quat_apply,
    quat_from_euler_xyz,
    quat_inv,
    quat_mul,
)

from leisaac.datagen.state_machine.base import StateMachineBase
from simulator.tasks.house_assembly.startup import LEGACY_J2_RAD, WARMUP_STEPS, home_action, refresh_first_observation
from simulator.tasks.house_assembly.success import (
    DEFAULT_SETTLE_STEPS,
    GREEN_CENTER_IN_ROOT,
    GREEN_HALF_HEIGHT_M,
    RED_CENTER_IN_ROOT,
    RED_HALF_HEIGHT_M,
    object_center_w,
    reset_stability_counter,
    update_house_stability,
)

# ---------------------------------------------------------------------------
# Module-level constants (tuned for 60 Hz Franka joint-position control)
# ---------------------------------------------------------------------------
_GREEN_NAME = "green_block"
_RED_NAME = "red_block"
_EE_BODY_NAME = "panda_hand"
_FRANKA_ARM_JOINT_NAMES = (
    "panda_joint1",
    "panda_joint2",
    "panda_joint3",
    "panda_joint4",
    "panda_joint5",
    "panda_joint6",
    "panda_joint7",
)

_GRIPPER_OPEN = 1.0
_GRIPPER_CLOSE = -1.0

_MAX_CARTESIAN_DELTA = 0.018
_SLOW_CARTESIAN_DELTA = 0.007  # gentle lowering onto green bridge flat top
_MAX_ROT_DELTA = 0.08
_IK_DLS_LAMBDA = 0.01

# TCP offset from panda_hand origin to fingertip pinch center along local +Z is ~0.1034 m;
# existing ToyBlocksCollectionStateMachine targets panda_hand directly above the object.
_PANDA_HAND_TO_TCP_Z = 0.1034

_HOVER_Z_OFFSET = 0.22  # hand height above red_block center when hovering
_GRASP_APPROACH_Z_OFFSET = 0.125  # pre-grasp hand height above red_block center
_GRASP_CLOSE_Z_OFFSET = _PANDA_HAND_TO_TCP_Z + 0.002  # hand height at grasp closure
_LIFT_Z_OFFSET = 0.26  # carry clearance above tabletop/block centers
_ALIGN_Z_OFFSET = _PANDA_HAND_TO_TCP_Z + GREEN_HALF_HEIGHT_M + RED_HALF_HEIGHT_M + 0.085
_PLACE_Z_OFFSET = _PANDA_HAND_TO_TCP_Z + GREEN_HALF_HEIGHT_M + RED_HALF_HEIGHT_M + 0.004
_RETREAT_Z_OFFSET = _ALIGN_Z_OFFSET + 0.06

_GRIPPER_DOWN_ROLL_W = math.pi
_GRIPPER_DOWN_PITCH_W = 0.0
# Gripper fingers open along EE local Y; red triangle thickness (35.39 mm) is along world Y
# in the nominal flat orientation, so yaw = 0 grasps across the 35.39 mm prism thickness.
_RED_GRASP_YAW_WORLD = 0.0

_LEGACY_REST_JOINT_POS = {
    "panda_joint1": 0.0,
    "panda_joint2": LEGACY_J2_RAD,
    "panda_joint3": 0.0,
    "panda_joint4": -3.0 * math.pi / 4.0,
    "panda_joint5": 0.0,
    "panda_joint6": math.pi / 2.0,
    "panda_joint7": math.pi / 4.0,
    "panda_finger_joint1": 0.04,
    "panda_finger_joint2": 0.04,
}

# 8 phases (total = 780 steps = 13.00 s at 60 Hz, well inside 20 s limit):
# 0: hover_red          (5 open home commands + 125 hover, or 130 hover for legacy diagnostics)
# 1: approach_red       (90)
# 2: grasp_red          (35)
# 3: lift_red           (85)
# 4: move_above_bridge  (165)
# 5: lower_to_bridge    (140, slow Cartesian delta for gentle seating)
# 6: open_and_pause     (25, open gripper stationary so roof settles cleanly)
# 7: retreat_and_settle (110, pure vertical retreat + >= 30 steps sustained check)
_PHASE_DURATIONS: tuple[int, ...] = (130, 90, 35, 85, 165, 140, 25, 110)
_PHASE_NAMES: tuple[str, ...] = (
    "hover_red",
    "approach_red",
    "grasp_red",
    "lift_red",
    "move_above_bridge",
    "lower_to_bridge",
    "open_and_pause",
    "retreat_and_settle",
)


def _constant_gripper(num_envs: int, device: torch.device, value: float) -> torch.Tensor:
    return torch.full((num_envs, 1), value, device=device)


def _clamp_delta(delta: torch.Tensor, max_norm: float) -> torch.Tensor:
    norm = torch.linalg.norm(delta, dim=-1, keepdim=True).clamp_min(1e-6)
    scale = torch.clamp(max_norm / norm, max=1.0)
    return delta * scale


def _shortest_quat(quat: torch.Tensor) -> torch.Tensor:
    return torch.where(quat[:, 0:1] < 0.0, -quat, quat)


def _find_body_index(robot, body_name: str) -> int:
    if hasattr(robot, "find_bodies"):
        body_ids, _ = robot.find_bodies(body_name)
        if len(body_ids) > 0:
            return int(body_ids[0])
    body_names = getattr(robot.data, "body_names", None)
    if body_names is not None and body_name in body_names:
        return body_names.index(body_name)
    return -1


class HouseAssemblyStateMachine(StateMachineBase):
    """Scripted teacher for stacking ``red_block`` onto flat-top ``green_block``."""

    MAX_STEPS: int = sum(_PHASE_DURATIONS) + 60
    PHASE_NAMES: tuple[str, ...] = _PHASE_NAMES

    def __init__(self, settle_steps: int = DEFAULT_SETTLE_STEPS, *, legacy_start: bool = False) -> None:
        # LeRobot omits the first five commands. Use the same scene-independent
        # home actions as paired evaluation. Old recordings began IK immediately.
        self._warmup_steps = 0 if legacy_start else WARMUP_STEPS
        self._legacy_start = legacy_start
        self._settle_steps: int = settle_steps
        self._step_count: int = 0
        self._episode_done: bool = False
        self._event: int = 0
        self._events_dt: list[int] = list(_PHASE_DURATIONS)
        self._ee_body_idx: int = -1
        self._jacobi_body_idx: int = -1
        self._arm_joint_ids: list[int] = []
        self._jacobi_joint_ids: list[int] = []
        self._rest_joint_pos: torch.Tensor | None = None
        self._initial_ee_pos_w: torch.Tensor | None = None
        self._grasp_anchor_w: torch.Tensor | None = None
        self._place_anchor_w: torch.Tensor | None = None

    def setup(self, env) -> None:
        robot = env.scene["robot"]
        self._ee_body_idx = _find_body_index(robot, _EE_BODY_NAME)
        joint_names = list(robot.data.joint_names)
        missing = [j for j in _FRANKA_ARM_JOINT_NAMES if j not in joint_names]
        if missing:
            raise ValueError(f"Missing Franka joints {missing} in {joint_names}")
        self._arm_joint_ids = [joint_names.index(j) for j in _FRANKA_ARM_JOINT_NAMES]

        if self._ee_body_idx < 0:
            raise ValueError(f"Could not find body '{_EE_BODY_NAME}' in Franka.")
        if robot.is_fixed_base:
            self._jacobi_body_idx = self._ee_body_idx - 1
            self._jacobi_joint_ids = self._arm_joint_ids
        else:
            self._jacobi_body_idx = self._ee_body_idx
            self._jacobi_joint_ids = [jid + 6 for jid in self._arm_joint_ids]

        if self._legacy_start:
            # Historical diagnostics also require the old joint defaults in
            # the environment, since generate.py calls env.reset after setup.
            self._rest_joint_pos = torch.zeros(env.num_envs, len(joint_names), device=env.device)
            for idx, name in enumerate(joint_names):
                if name in _LEGACY_REST_JOINT_POS:
                    self._rest_joint_pos[:, idx] = _LEGACY_REST_JOINT_POS[name]
        else:
            self._rest_joint_pos = robot.data.default_joint_pos.clone()

        robot.write_joint_state_to_sim(
            position=self._rest_joint_pos,
            velocity=torch.zeros_like(self._rest_joint_pos),
        )
        env.sim.step(render=False)
        env.scene.update(dt=env.physics_dt)
        reset_stability_counter(env)

    def pre_step(self, env) -> None:
        """Score the previous step only after a recorded action has executed."""
        if self._event == 0 and self._step_count <= self._warmup_steps:
            if self._step_count in (0, self._warmup_steps):
                reset_stability_counter(env)
            if not self._legacy_start and self._step_count == self._warmup_steps:
                refresh_first_observation(env)
            return
        self.success_mask(env)

    def success_mask(self, env) -> torch.Tensor:
        """Score the current state, including the last env.step before recording ends.

        generate.py calls this after the last action with no intervening
        pre_step. The shared counter ignores repeat reads of the same step.
        """
        return update_house_stability(
            env,
            green_block_name=_GREEN_NAME,
            red_block_name=_RED_NAME,
            settle_steps=self._settle_steps,
        )

    def check_success(self, env) -> bool:
        return bool(self.success_mask(env).all().item())

    def check_early_failure(self, env) -> bool:
        return False

    def compute_phase_target(self, env) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, float]:
        """Return (target_pos_w, target_quat_w, gripper_cmd, max_cartesian_delta) for current phase."""
        robot = env.scene["robot"]
        device = env.device
        num_envs = env.num_envs

        green_data = env.scene[_GREEN_NAME].data
        red_data = env.scene[_RED_NAME].data
        green_center_w = object_center_w(green_data.root_pos_w, green_data.root_quat_w, GREEN_CENTER_IN_ROOT)
        red_center_w = object_center_w(red_data.root_pos_w, red_data.root_quat_w, RED_CENTER_IN_ROOT)

        if self._step_count == self._warmup_steps and self._event == 0:
            self._initial_ee_pos_w = self._ee_pos_w(robot).clone()
            self._grasp_anchor_w = red_center_w.clone()
            self._place_anchor_w = None

        # Freeze grasp XY right before descent so small finger contacts don't chase the block.
        if self._event == 1 and self._step_count == 0:
            self._grasp_anchor_w = red_center_w.clone()

        # Freeze bridge placement XY at start of lowering so release stays dead-vertical.
        if self._event == 5 and self._step_count == 0:
            self._place_anchor_w = green_center_w.clone()

        grasp_ref = self._grasp_anchor_w if self._grasp_anchor_w is not None else red_center_w
        place_ref = self._place_anchor_w if self._place_anchor_w is not None else green_center_w

        dtype = green_center_w.dtype
        target_quat_w = quat_from_euler_xyz(
            torch.full((num_envs,), _GRIPPER_DOWN_ROLL_W, device=device, dtype=dtype),
            torch.full((num_envs,), _GRIPPER_DOWN_PITCH_W, device=device, dtype=dtype),
            torch.full((num_envs,), _RED_GRASP_YAW_WORLD, device=device, dtype=dtype),
        )

        max_delta = _MAX_CARTESIAN_DELTA
        if self._event == 0:  # hover_red
            target = red_center_w.clone()
            target[:, 2] += _HOVER_Z_OFFSET
            if self._initial_ee_pos_w is not None:
                hover_step = self._step_count - self._warmup_steps
                hover_steps = self._events_dt[0] - self._warmup_steps
                alpha = min(hover_step / max(hover_steps - 1, 1), 1.0)
                target = (1.0 - alpha) * self._initial_ee_pos_w + alpha * target
            gripper = _constant_gripper(num_envs, device, _GRIPPER_OPEN)
        elif self._event == 1:  # approach_red
            target = grasp_ref.clone()
            target[:, 2] += _GRASP_APPROACH_Z_OFFSET
            alpha = min(self._step_count / max(self._events_dt[1] - 1, 1), 1.0)
            target[:, 2] = grasp_ref[:, 2] + (1.0 - alpha) * _GRASP_APPROACH_Z_OFFSET + alpha * _GRASP_CLOSE_Z_OFFSET
            gripper = _constant_gripper(num_envs, device, _GRIPPER_OPEN)
        elif self._event == 2:  # grasp_red
            target = grasp_ref.clone()
            target[:, 2] += _GRASP_CLOSE_Z_OFFSET
            gripper = _constant_gripper(num_envs, device, _GRIPPER_CLOSE)
        elif self._event == 3:  # lift_red
            target = grasp_ref.clone()
            target[:, 2] += _LIFT_Z_OFFSET
            gripper = _constant_gripper(num_envs, device, _GRIPPER_CLOSE)
        elif self._event == 4:  # move_above_bridge
            target = green_center_w.clone()
            target[:, 2] += _ALIGN_Z_OFFSET
            gripper = _constant_gripper(num_envs, device, _GRIPPER_CLOSE)
        elif self._event == 5:  # lower_to_bridge (slow, gentle descent)
            target = place_ref.clone()
            alpha = min(self._step_count / max(self._events_dt[5] - 1, 1), 1.0)
            target[:, 2] = place_ref[:, 2] + (1.0 - alpha) * _ALIGN_Z_OFFSET + alpha * _PLACE_Z_OFFSET
            gripper = _constant_gripper(num_envs, device, _GRIPPER_CLOSE)
            max_delta = _SLOW_CARTESIAN_DELTA
        elif self._event == 6:  # open_and_pause (stationary release)
            target = place_ref.clone()
            target[:, 2] += _PLACE_Z_OFFSET
            gripper = _constant_gripper(num_envs, device, _GRIPPER_OPEN)
            max_delta = _SLOW_CARTESIAN_DELTA
        else:  # retreat_and_settle (pure vertical lift + hold for stability counter)
            target = place_ref.clone()
            target[:, 2] += _RETREAT_Z_OFFSET
            gripper = _constant_gripper(num_envs, device, _GRIPPER_OPEN)
            max_delta = _SLOW_CARTESIAN_DELTA

        return target, target_quat_w, gripper, max_delta

    def get_action(self, env) -> torch.Tensor:
        if self._event == 0 and self._step_count < self._warmup_steps:
            return home_action(env)
        target_pos_w, target_quat_w, gripper_cmd, max_delta = self.compute_phase_target(env)
        return self._joint_position_franka_action(env, target_pos_w, target_quat_w, gripper_cmd, max_delta)

    def advance(self) -> None:
        if self._episode_done:
            return
        self._step_count += 1
        if self._step_count < self._events_dt[self._event]:
            return
        self._event += 1
        self._step_count = 0
        if self._event >= len(self._events_dt):
            self._episode_done = True

    def reset(self) -> None:
        self._step_count = 0
        self._episode_done = False
        self._event = 0
        self._initial_ee_pos_w = None
        self._grasp_anchor_w = None
        self._place_anchor_w = None

    # ------------------------------------------------------------------
    # IK helpers (aligned with ToyBlocksCollectionStateMachine)
    # ------------------------------------------------------------------

    def _ee_pos_w(self, robot) -> torch.Tensor:
        body_idx = self._ee_body_idx if self._ee_body_idx >= 0 else -1
        return robot.data.body_pos_w[:, body_idx, :]

    def _ee_quat_w(self, robot) -> torch.Tensor:
        body_idx = self._ee_body_idx if self._ee_body_idx >= 0 else -1
        return robot.data.body_quat_w[:, body_idx, :]

    def _joint_position_franka_action(
        self,
        env,
        target_pos_w: torch.Tensor,
        target_quat_w: torch.Tensor,
        gripper_cmd: torch.Tensor,
        max_cartesian_delta: float,
    ) -> torch.Tensor:
        robot = env.scene["robot"]
        root_pos_w = robot.data.root_pos_w
        root_quat_w = robot.data.root_quat_w
        root_quat_inv = quat_inv(root_quat_w)

        target_pos_root = quat_apply(root_quat_inv, target_pos_w - root_pos_w)
        ee_pos_root = quat_apply(root_quat_inv, self._ee_pos_w(robot) - root_pos_w)
        delta_pos_root = _clamp_delta(target_pos_root - ee_pos_root, max_cartesian_delta)

        delta_quat_w = _shortest_quat(quat_mul(target_quat_w, quat_inv(self._ee_quat_w(robot))))
        delta_rot_w = axis_angle_from_quat(delta_quat_w)
        delta_rot_root = _clamp_delta(quat_apply(root_quat_inv, delta_rot_w), _MAX_ROT_DELTA)

        pose_delta_root = torch.cat([delta_pos_root, delta_rot_root], dim=-1)
        joint_pos_target = self._arm_joint_pos(robot) + self._compute_delta_joint_pos(
            pose_delta_root, self._ee_jacobian_root(robot)
        )
        joint_pos_target = self._clamp_arm_joint_pos(robot, joint_pos_target)
        return torch.cat([joint_pos_target, gripper_cmd], dim=-1)

    def _arm_joint_pos(self, robot) -> torch.Tensor:
        if not self._arm_joint_ids:
            raise RuntimeError("setup() must run before requesting actions.")
        return robot.data.joint_pos[:, self._arm_joint_ids]

    def _ee_jacobian_root(self, robot) -> torch.Tensor:
        if self._jacobi_body_idx < 0 or not self._jacobi_joint_ids:
            raise RuntimeError("setup() must run before requesting actions.")
        jacobian = robot.root_physx_view.get_jacobians()[
            :, self._jacobi_body_idx, :, self._jacobi_joint_ids
        ].clone()
        root_rot_matrix = matrix_from_quat(quat_inv(robot.data.root_quat_w))
        jacobian[:, :3, :] = torch.bmm(root_rot_matrix, jacobian[:, :3, :])
        jacobian[:, 3:, :] = torch.bmm(root_rot_matrix, jacobian[:, 3:, :])
        return jacobian

    def _compute_delta_joint_pos(self, pose_delta: torch.Tensor, jacobian: torch.Tensor) -> torch.Tensor:
        jacobian_t = torch.transpose(jacobian, dim0=1, dim1=2)
        lambda_matrix = (_IK_DLS_LAMBDA**2) * torch.eye(
            jacobian.shape[1], device=jacobian.device, dtype=jacobian.dtype
        )
        delta_joint_pos = (
            jacobian_t @ torch.inverse(jacobian @ jacobian_t + lambda_matrix) @ pose_delta.unsqueeze(-1)
        )
        return delta_joint_pos.squeeze(-1)

    def _clamp_arm_joint_pos(self, robot, joint_pos: torch.Tensor) -> torch.Tensor:
        joint_pos_limits = getattr(robot.data, "soft_joint_pos_limits", None)
        if joint_pos_limits is None:
            joint_pos_limits = getattr(robot.data, "joint_pos_limits", None)
        if joint_pos_limits is None:
            return joint_pos
        arm_joint_pos_limits = joint_pos_limits[:, self._arm_joint_ids, :]
        return torch.clamp(joint_pos, arm_joint_pos_limits[..., 0], arm_joint_pos_limits[..., 1])

    @property
    def is_episode_done(self) -> bool:
        return self._episode_done

    @property
    def step_count(self) -> int:
        return self._step_count

    @property
    def task_object_names(self) -> tuple[str, ...]:
        return (_GREEN_NAME, _RED_NAME)
