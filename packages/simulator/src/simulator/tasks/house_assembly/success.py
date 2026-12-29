"""Per-physics-step geometry, release, and stillness checks for House Assembly.

Stacks ``red_block`` (Triangle roof, 70.71 x 35.39 x 35.36 mm) centered on top
of ``green_block`` (BridgeCompound flat-top base, 64.26 x 38.55 x 38.55 mm).

All geometric offsets and local frame axes are derived directly from the USD
meshes (``BridgeCompound.usda`` and ``Triangle.usd``) and the verified
root-to-object transforms in ``docs/entry-level/ground-truth/object-frames.json``.
Comparing geometric bounding-box centers rather than raw USD roots eliminates
the asymmetric 15-20 mm root-origin offsets present in both assets.
These checks reject visibly separated or interpenetrating faces. Physical
support by the bridge and table still needs independent contact diagnostics.
"""

from __future__ import annotations

import torch
from isaaclab.utils.math import quat_apply

# ---------------------------------------------------------------------------
# USD-measured geometric constants (metres, in each asset's Root-local frame)
# ---------------------------------------------------------------------------

# BridgeCompound.usda: O-frame span=64.26 mm (+Oz), thickness=38.55 mm (+Ox),
# height=38.55 mm (+Oy points toward arch opening, so -Oy is flat-top normal).
GREEN_CENTER_IN_ROOT: tuple[float, float, float] = (0.015462, 0.005959, 0.001876)
GREEN_SPAN_AXIS_R: tuple[float, float, float] = (0.0, 0.0, 1.0)
GREEN_THICK_AXIS_R: tuple[float, float, float] = (0.31717777, -0.94836610, 0.0)
GREEN_FLAT_UP_AXIS_R: tuple[float, float, float] = (-0.94836610, -0.31717777, 0.0)
GREEN_FLAT_TOP_ROT_WXYZ: tuple[float, float, float, float] = (0.697919, -0.113615, 0.697919, -0.113615)
GREEN_HALF_HEIGHT_M: float = 0.019277  # 38.55 / 2 mm

# Triangle.usd: O-frame long base=70.71 mm (+Ox), thickness=35.39 mm (+Oy),
# base-to-ridge height=35.36 mm (+Oz).
RED_CENTER_IN_ROOT: tuple[float, float, float] = (-0.019756, 0.004291, 0.000128)
RED_LONG_BASE_AXIS_R: tuple[float, float, float] = (-0.70710678, -0.70710678, 0.0)
RED_RIDGE_UP_AXIS_R: tuple[float, float, float] = (-0.70710678, 0.70710678, 0.0)
RED_FLAT_BASE_ROT_WXYZ: tuple[float, float, float, float] = (0.270598, -0.270598, 0.653281, 0.653281)
RED_HALF_HEIGHT_M: float = 0.017678  # 35.36 / 2 mm
RED_HALF_LENGTH_M: float = 0.035355
RED_HALF_WIDTH_M: float = 0.017695

# Nominal center-to-center height along green flat-top normal when flush-stacked:
# 19.277 + 17.678 = 36.955 mm.
NOMINAL_STACK_DZ_M: float = GREEN_HALF_HEIGHT_M + RED_HALF_HEIGHT_M

# ---------------------------------------------------------------------------
# Five-condition default thresholds (unit-documented, configurable)
# ---------------------------------------------------------------------------

SPAN_TOLERANCE_M: float = 0.015  # +/-15 mm along green bridge 64.26 mm span
THICK_TOLERANCE_M: float = 0.012  # +/-12 mm along green bridge 38.55 mm width
STACK_DZ_RANGE_M: tuple[float, float] = (NOMINAL_STACK_DZ_M - 0.006, NOMINAL_STACK_DZ_M + 0.008)
# Team geometry tolerance, in addition to the coarse center-height window.
# The centered-stack calibration settled within 0.01 mm of flush. Allow 1 mm
# for small residual pose and collider errors, without accepting a 7 mm gap.
MAX_SEATING_GAP_M: float = 0.001
MAX_TILT_DEG: float = 10.0  # upright tolerance for both green base and red roof
MAX_YAW_ALIGN_DEG: float = 15.0  # roof long-base alignment with bridge span (180-deg symmetric)
MIN_FINGER_OPEN_SUM_M: float = 0.065  # sum of panda_finger_joint1 + joint2 (max open = 0.08 m)
MIN_EE_CLEARANCE_ABOVE_ROOF_M: float = 0.040  # TCP clearance above roof apex
MAX_SETTLE_LIN_SPEED_M_S: float = 0.015  # linear speed threshold for both blocks
DEFAULT_SETTLE_STEPS: int = 30  # 0.50 s at 60 Hz

_FINGER_JOINT_NAMES: tuple[str, str] = ("panda_finger_joint1", "panda_finger_joint2")
_STABLE_COUNTER_ATTR = "_house_assembly_stable_steps"
_LAST_STEP_ATTR = "_house_assembly_last_step"
_VALID_ATTR = "_house_assembly_measurement_valid"
_INVALID_ATTR = "_house_assembly_measurement_invalid"


def _vec_tensor(vec: tuple[float, float, float], batch: int, device, dtype) -> torch.Tensor:
    return torch.tensor(vec, device=device, dtype=dtype).unsqueeze(0).expand(batch, 3)


def object_center_w(pos_w: torch.Tensor, quat_w: torch.Tensor, center_in_root: tuple[float, float, float]) -> torch.Tensor:
    """World-frame geometric bounding-box center from root pose and local center offset."""
    offset_r = _vec_tensor(center_in_root, pos_w.shape[0], pos_w.device, pos_w.dtype)
    return pos_w + quat_apply(quat_w, offset_r)


def _unit_axis_w(quat_w: torch.Tensor, axis_in_root: tuple[float, float, float]) -> torch.Tensor:
    axis_r = _vec_tensor(axis_in_root, quat_w.shape[0], quat_w.device, quat_w.dtype)
    vec = quat_apply(quat_w, axis_r)
    return vec / torch.linalg.norm(vec, dim=-1, keepdim=True).clamp_min(1e-8)


def _gripper_measurements(env, red_center_w: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """Measure both named fingers and the actual TCP. Missing measurements are NaN."""
    n = red_center_w.shape[0]
    missing = red_center_w.new_full((n,), torch.nan)
    finger_sum = clearance = missing
    try:
        robot = env.scene["robot"].data
        joints = robot.joint_names or ()
        q = robot.joint_pos
        if q.shape == (n, len(joints)) and all(joints.count(name) == 1 for name in _FINGER_JOINT_NAMES):
            a, b = (joints.index(name) for name in _FINGER_JOINT_NAMES)
            finger_sum = q[:, a] + q[:, b]
    except (KeyError, AttributeError):
        pass
    try:
        # FrameTransformer resolves frame order at runtime. A hand body origin
        # is 103.4 mm away from the TCP and cannot certify TCP clearance.
        frame = env.scene["ee_frame"].data
        names = frame.target_frame_names or ()
        positions = frame.target_pos_w
        if names.count("end_effector") == 1 and positions.shape == (n, len(names), 3):
            tcp = positions[:, names.index("end_effector"), :]
            clearance = torch.where(
                torch.isfinite(tcp).all(dim=-1), tcp[:, 2] - (red_center_w[:, 2] + RED_HALF_HEIGHT_M), missing
            )
    except (KeyError, AttributeError):
        pass
    return finger_sum, clearance


def house_stack_metrics(
    env,
    green_block_name: str = "green_block",
    red_block_name: str = "red_block",
) -> dict[str, torch.Tensor]:
    """Compute interpretable per-env physical stacking metrics (metres and degrees)."""
    green = env.scene[green_block_name].data
    red = env.scene[red_block_name].data

    green_center = object_center_w(green.root_pos_w, green.root_quat_w, GREEN_CENTER_IN_ROOT)
    red_center = object_center_w(red.root_pos_w, red.root_quat_w, RED_CENTER_IN_ROOT)
    delta_w = red_center - green_center

    green_span_w = _unit_axis_w(green.root_quat_w, GREEN_SPAN_AXIS_R)
    green_thick_w = _unit_axis_w(green.root_quat_w, GREEN_THICK_AXIS_R)
    green_up_w = _unit_axis_w(green.root_quat_w, GREEN_FLAT_UP_AXIS_R)

    red_long_w = _unit_axis_w(red.root_quat_w, RED_LONG_BASE_AXIS_R)
    red_up_w = _unit_axis_w(red.root_quat_w, RED_RIDGE_UP_AXIS_R)

    span_offset = (delta_w * green_span_w).sum(dim=-1)
    thick_offset = (delta_w * green_thick_w).sum(dim=-1)
    up_offset = (delta_w * green_up_w).sum(dim=-1)
    planar_error = torch.sqrt(span_offset**2 + thick_offset**2)

    green_tilt_deg = torch.rad2deg(torch.acos(green_up_w[:, 2].clamp(-1.0, 1.0)))
    red_tilt_deg = torch.rad2deg(torch.acos(red_up_w[:, 2].clamp(-1.0, 1.0)))
    align_cos = (red_long_w * green_span_w).sum(dim=-1).abs().clamp(0.0, 1.0)
    yaw_align_deg = torch.rad2deg(torch.acos(align_cos))

    green_speed = torch.linalg.norm(green.root_lin_vel_w, dim=-1)
    red_speed = torch.linalg.norm(red.root_lin_vel_w, dim=-1)

    # Signed distance of the roof's base center to the bridge top plane.
    # The XY and tilt limits place that witness point inside the bridge top.
    support_gap = up_offset - GREEN_HALF_HEIGHT_M - RED_HALF_HEIGHT_M * (red_up_w * green_up_w).sum(-1)
    # The lowest of all four base corners. Checking the entire bottom against
    # the extended plane is conservative for a tilted, overhanging roof.
    red_width_w = torch.linalg.cross(red_up_w, red_long_w, dim=-1)
    lowest_gap = (
        support_gap
        - RED_HALF_LENGTH_M * (red_long_w * green_up_w).sum(-1).abs()
        - RED_HALF_WIDTH_M * (red_width_w * green_up_w).sum(-1).abs()
    )
    finger_sum, clearance = _gripper_measurements(env, red_center)
    measured = (span_offset, thick_offset, up_offset, lowest_gap, green_speed, red_speed, finger_sum, clearance)
    valid = torch.isfinite(torch.stack(measured, dim=-1)).all(dim=-1)
    for quat in (green.root_quat_w, red.root_quat_w):
        valid &= (torch.linalg.norm(quat, dim=-1) - 1.0).abs() < 1e-3

    return {
        "green_center_w": green_center,
        "red_center_w": red_center,
        "span_offset_m": span_offset,
        "thick_offset_m": thick_offset,
        "up_offset_m": up_offset,
        "planar_error_m": planar_error,
        "green_tilt_deg": green_tilt_deg,
        "red_tilt_deg": red_tilt_deg,
        "yaw_align_deg": yaw_align_deg,
        "green_speed_m_s": green_speed,
        "red_speed_m_s": red_speed,
        "support_gap_m": support_gap,
        "lowest_gap_m": lowest_gap,
        "finger_open_sum_m": finger_sum,
        "tcp_clearance_m": clearance,
        "measurement_valid": valid,
    }


def house_stacked_instant(
    env,
    green_block_name: str = "green_block",
    red_block_name: str = "red_block",
    span_tolerance: float = SPAN_TOLERANCE_M,
    thick_tolerance: float = THICK_TOLERANCE_M,
    dz_range: tuple[float, float] = STACK_DZ_RANGE_M,
    max_tilt_deg: float = MAX_TILT_DEG,
    max_yaw_align_deg: float = MAX_YAW_ALIGN_DEG,
    min_finger_open_sum: float = MIN_FINGER_OPEN_SUM_M,
    min_ee_clearance: float = MIN_EE_CLEARANCE_ABOVE_ROOF_M,
    max_lin_speed: float = MAX_SETTLE_LIN_SPEED_M_S,
    *,
    metrics: dict[str, torch.Tensor] | None = None,
) -> torch.Tensor:
    """Single-step geometric, release, and stillness check before sustained-step counting."""
    m = metrics if metrics is not None else house_stack_metrics(env, green_block_name, red_block_name)

    # 1. Horizontal centering on green bridge flat top
    centered = (m["span_offset_m"].abs() <= span_tolerance) & (m["thick_offset_m"].abs() <= thick_tolerance)
    # 2. Vertical seating on flat top (neither penetrating nor hovering)
    seated = (
        (m["up_offset_m"] >= dz_range[0])
        & (m["up_offset_m"] <= dz_range[1])
        & (m["support_gap_m"] <= MAX_SEATING_GAP_M)
        & (m["lowest_gap_m"] >= -MAX_SEATING_GAP_M)
    )
    # 3. Both blocks upright and roof aligned with bridge span
    upright_and_aligned = (
        (m["green_tilt_deg"] <= max_tilt_deg)
        & (m["red_tilt_deg"] <= max_tilt_deg)
        & (m["yaw_align_deg"] <= max_yaw_align_deg)
    )
    # 4. Gripper open, TCP clear, and blocks settled
    released = (m["finger_open_sum_m"] >= min_finger_open_sum) & (m["tcp_clearance_m"] >= min_ee_clearance)
    still = (m["green_speed_m_s"] < max_lin_speed) & (m["red_speed_m_s"] < max_lin_speed)

    return m["measurement_valid"] & centered & seated & upright_and_aligned & released & still


def reset_stability_counter(env, env_ids=None) -> None:
    """Forget counts, clock and data-quality flags only for the selected episodes."""
    counter = getattr(env, _STABLE_COUNTER_ATTR, None)
    if env_ids is None or counter is None or counter.shape != (env.num_envs,):
        zeros = torch.zeros(env.num_envs, dtype=torch.int64, device=env.device)
        setattr(env, _STABLE_COUNTER_ATTR, zeros)
        setattr(env, _LAST_STEP_ATTR, torch.full_like(zeros, -1))
        setattr(env, _VALID_ATTR, torch.zeros_like(zeros, dtype=torch.bool))
        setattr(env, _INVALID_ATTR, torch.zeros_like(zeros, dtype=torch.bool))
    else:
        # A caller may reset outside the inference_mode used during rollout.
        # Never write into tensors owned by that earlier inference context.
        for name, value in ((_STABLE_COUNTER_ATTR, 0), (_LAST_STEP_ATTR, -1), (_VALID_ATTR, False), (_INVALID_ATTR, False)):
            values = getattr(env, name).clone()
            values[env_ids] = value
            setattr(env, name, values)
    env._house_assembly_metrics = None


def _step_ids(env, step_id: int | torch.Tensor | None, counter: torch.Tensor) -> torch.Tensor:
    """House Assembly uses one physical step per env.step (decimation=1)."""
    if step_id is None:
        step_id = getattr(env, "episode_length_buf", None)
    if step_id is None:
        step_id = getattr(env, "common_step_counter", None)
    if step_id is None:
        raise ValueError("Supply step_id when the environment has no step counter")
    step = torch.as_tensor(step_id, device=counter.device)
    if step.dtype not in (torch.int32, torch.int64) or (step.ndim and step.shape != counter.shape):
        raise ValueError("step_id must be an integer scalar or one integer per environment")
    return step.expand_as(counter)


def update_house_stability(
    env,
    green_block_name: str = "green_block",
    red_block_name: str = "red_block",
    span_tolerance: float = SPAN_TOLERANCE_M,
    thick_tolerance: float = THICK_TOLERANCE_M,
    dz_range: tuple[float, float] = STACK_DZ_RANGE_M,
    max_tilt_deg: float = MAX_TILT_DEG,
    max_yaw_align_deg: float = MAX_YAW_ALIGN_DEG,
    min_finger_open_sum: float = MIN_FINGER_OPEN_SUM_M,
    min_ee_clearance: float = MIN_EE_CLEARANCE_ABOVE_ROOF_M,
    max_lin_speed: float = MAX_SETTLE_LIN_SPEED_M_S,
    settle_steps: int = DEFAULT_SETTLE_STEPS,
    *,
    step_id: int | torch.Tensor | None = None,
) -> torch.Tensor:
    """Count consecutive *distinct* physics steps. Step zero is an unscored reset.

    For raw simulator loops supply one-based step_id and explicitly reset each
    episode. A missing measurement invalidates the affected episode, even if
    the sensor later recovers. Read env._house_assembly_measurement_invalid to
    distinguish these episodes from policy failures.
    """
    if settle_steps < 1:
        raise ValueError("settle_steps must be positive")
    counter = getattr(env, _STABLE_COUNTER_ATTR, None)
    if counter is None or counter.shape != (env.num_envs,):
        reset_stability_counter(env)
        counter = getattr(env, _STABLE_COUNTER_ATTR)
    step = _step_ids(env, step_id, counter)
    previous = getattr(env, _LAST_STEP_ATTR)
    m = house_stack_metrics(env, green_block_name, red_block_name)
    instant_ok = house_stacked_instant(
        env,
        green_block_name=green_block_name,
        red_block_name=red_block_name,
        span_tolerance=span_tolerance,
        thick_tolerance=thick_tolerance,
        dz_range=dz_range,
        max_tilt_deg=max_tilt_deg,
        max_yaw_align_deg=max_yaw_align_deg,
        min_finger_open_sum=min_finger_open_sum,
        min_ee_clearance=min_ee_clearance,
        max_lin_speed=max_lin_speed,
        metrics=m,
    )
    active = step > 0
    fresh = ~active | ((step == 1) & (step != previous))
    invalid = (getattr(env, _INVALID_ATTR) & ~fresh) | (active & ~m["measurement_valid"])
    # Repeated reads cannot create additional evidence. A skipped physics
    # step breaks continuity, so start a new run at the current good sample.
    advanced = torch.where(step == previous + 1, counter + 1, 1)
    counted = torch.where(step == previous, counter, advanced)
    counter = torch.where(active & instant_ok & ~invalid, counted, 0)
    # Clone because Isaac Lab increments episode_length_buf in place.
    setattr(env, _LAST_STEP_ATTR, step.clone())
    env._house_assembly_metrics = m
    setattr(env, _VALID_ATTR, m["measurement_valid"])
    setattr(env, _INVALID_ATTR, invalid)
    setattr(env, _STABLE_COUNTER_ATTR, counter)
    return counter >= settle_steps


def house_stacked_sustained(
    env,
    green_block_cfg,
    red_block_cfg,
    span_tolerance: float = SPAN_TOLERANCE_M,
    thick_tolerance: float = THICK_TOLERANCE_M,
    dz_range: tuple[float, float] = STACK_DZ_RANGE_M,
    max_tilt_deg: float = MAX_TILT_DEG,
    max_yaw_align_deg: float = MAX_YAW_ALIGN_DEG,
    min_finger_open_sum: float = MIN_FINGER_OPEN_SUM_M,
    min_ee_clearance: float = MIN_EE_CLEARANCE_ABOVE_ROOF_M,
    max_lin_speed: float = MAX_SETTLE_LIN_SPEED_M_S,
    settle_steps: int = DEFAULT_SETTLE_STEPS,
) -> torch.Tensor:
    """Termination term wrapper accepting IsaacLab SceneEntityCfg arguments."""
    return update_house_stability(
        env,
        green_block_name=green_block_cfg.name,
        red_block_name=red_block_cfg.name,
        span_tolerance=span_tolerance,
        thick_tolerance=thick_tolerance,
        dz_range=dz_range,
        max_tilt_deg=max_tilt_deg,
        max_yaw_align_deg=max_yaw_align_deg,
        min_finger_open_sum=min_finger_open_sum,
        min_ee_clearance=min_ee_clearance,
        max_lin_speed=max_lin_speed,
        settle_steps=settle_steps,
    )
