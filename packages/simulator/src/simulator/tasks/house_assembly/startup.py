"""Fixed-case House Assembly reset shared by replay diagnostics and paired rollouts.

A case supplies *only* the two environment-local XY positions, light and task text.
Object Z, orientation, joint state and drive targets come from the task defaults.
The five open-gripper home steps provide a common student start. They do not
reconstruct the five omitted, scene-dependent teacher actions.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Callable, Mapping, Sequence

import torch

from simulator.tasks.house_assembly.success import reset_stability_counter

WARMUP_STEPS = 5
HOME_J2_RAD = math.radians(-34.0)
LEGACY_J2_RAD = math.radians(-45.0)  # historical diagnostics only
CAMERAS = ("front", "wrist")
FXAA_OP = 2  # Isaac Sim 5.1 RTX post-processing setting
_BLOCKS = ("green_block", "red_block")
_LIGHT_COLOR = (0.75, 0.75, 0.75)  # randomize_light with color_variation=0


def home_action(env) -> torch.Tensor:
    """Seven absolute arm angle targets from this configuration and open fingers."""
    arm = env.scene["robot"].data.default_joint_pos[:, :7]
    return torch.cat([arm, torch.ones_like(arm[:, :1])], dim=1)


def refresh_first_observation(env) -> None:
    """Synchronize both cameras and the LeRobot pre-step cache without advancing physics.

    The 30 Hz sensor clock must start at physics step five, before the first
    60 Hz action. The old pre-step image can otherwise date from step four.
    """
    sensors = getattr(env.scene, "sensors", {})
    if not any(name in sensors for name in CAMERAS):
        return  # Deliberately camera-free physics diagnostics.
    if not all(name in sensors for name in CAMERAS):
        raise RuntimeError("House Assembly requires both cameras or neither")
    if env.sim.get_setting("/rtx/post/aa/op") != FXAA_OP:
        raise RuntimeError("Expected FXAA for the House Assembly start observation")
    before = env.episode_length_buf.clone()
    for name in CAMERAS:
        env.scene[name].reset()
    env.sim.render()
    policy_obs = env.obs_buf["policy"]
    for name in CAMERAS:
        camera = env.scene[name]
        if not math.isclose(camera.cfg.update_period, 1 / 30, abs_tol=1e-9):
            raise RuntimeError(f"Unexpected {name} sensor period")
        camera.update(0.0, force_recompute=True)
        image = camera.data.output["rgb"]
        if image.shape != policy_obs[name].shape or image.dtype != policy_obs[name].dtype:
            raise RuntimeError(f"Unexpected {name} policy image format")
        # mdp.image returns a clone. A renderer refresh alone leaves the
        # recorder's PreStepFlatPolicyObservationsRecorder on the old image.
        policy_obs[name] = image.clone()
    if not torch.equal(before, env.episode_length_buf):
        raise RuntimeError("Camera refresh advanced the physics clock")


def _pair(case: Mapping, key: str) -> tuple[float, float]:
    values = case[key]
    if isinstance(values, str) or len(values) != 2 or not all(math.isfinite(v) for v in values):
        raise ValueError(f"Expected two finite numbers in {key}")
    return float(values[0]), float(values[1])


def _fixed_reset(env, cases, seed):
    from simulator.utils.scene_factors import env_prims

    # Replace the three task-specific reset events only during env.reset(). Doing
    # this before sim.forward() keeps the reset render and initial observations
    # from ever seeing an unrelated randomly sampled scene.
    forms = {env.cfg.reference_text(k): k for k in env.cfg.reference_weights}
    xy = {name: [_pair(c, name.split("_")[0] + "_xy") for c in cases] for name in _BLOCKS}
    lights = [_pair(c, "lighting") for c in cases]
    for i, case in enumerate(cases):
        if case["instruction"] not in forms:
            raise ValueError(f"Unsupported House Assembly instruction in slot {i}")
        if lights[i][0] < 0 or lights[i][1] <= 0:
            raise ValueError(f"Invalid lighting in slot {i}")
        if math.dist(xy["green_block"][i], xy["red_block"][i]) < env.cfg.min_object_distance:
            raise ValueError(f"Blocks too close in slot {i}")

    def set_blocks(env, env_ids):
        for name in _BLOCKS:
            obj = env.scene[name]
            default = obj.data.default_root_state.clone()
            default[:, :2] = default.new_tensor(xy[name])
            default[:, :3] += env.scene.env_origins
            obj.write_root_pose_to_sim(default[:, :7])
            obj.write_root_velocity_to_sim(default[:, 7:13])
        # Isaac Lab reset_scene_to_default() resets q and qdot but leaves drive
        # targets unchanged unless reset_joint_targets=True.
        robot = env.scene["robot"]
        robot.set_joint_position_target(robot.data.default_joint_pos)
        robot.set_joint_velocity_target(robot.data.default_joint_vel)

    def set_lighting(env, env_ids):
        prims = env_prims(env.scene, "rect_light", range(env.num_envs))
        for prim, (intensity, temperature) in zip(prims, lights, strict=True):
            for key, value in (
                ("intensity", intensity), ("color", _LIGHT_COLOR),
                ("enableColorTemperature", True), ("colorTemperature", temperature),
            ):
                if not prim.GetAttribute("inputs:" + key).Set(value):
                    raise RuntimeError(f"Cannot set rect_light {key}")

    def set_text(env, env_ids):
        env.object_reference_forms = [forms[c["instruction"]] for c in cases]

    replacements = {
        "reset_objects_apart": set_blocks,
        "randomize_light": set_lighting,
        "choose_object_references": set_text,
    }
    manager = env.event_manager
    old_terms = {}
    try:
        for name in manager.active_terms["reset"]:
            original = manager.get_term_cfg(name)
            key = getattr(original.func, "__name__", type(original.func).__name__)
            if key in replacements:
                replacement = copy.copy(original)
                replacement.func = replacements.pop(key)
                replacement.params = {}
                old_terms[name] = original
                manager.set_term_cfg(name, replacement)
        if replacements:
            raise RuntimeError(f"Missing House Assembly reset events: {sorted(replacements)}")
        env.reset(seed=seed)
    finally:
        for name, term in old_terms.items():
            manager.set_term_cfg(name, term)


def _snapshot(env, cases):
    """Read live values for each slot. Reject missing, nonfinite or unpinned data."""
    from simulator.utils.scene_factors import env_prims

    robot = env.scene["robot"].data
    origins = env.scene.env_origins
    objects = {k: env.scene[k].data for k in _BLOCKS}
    prims = env_prims(env.scene, "rect_light", range(env.num_envs))
    states = []
    for i, (case, prim) in enumerate(zip(cases, prims, strict=True)):
        intensity = float(prim.GetAttribute("inputs:intensity").Get())
        temperature = float(prim.GetAttribute("inputs:colorTemperature").Get())
        color = list(prim.GetAttribute("inputs:color").Get())
        lighting = [intensity, temperature]
        if (not prim.GetAttribute("inputs:enableColorTemperature").Get()
                or not math.dist(lighting, case["lighting"]) <= 1e-3
                or not math.dist(color, _LIGHT_COLOR) <= 1e-6):
            raise RuntimeError(f"Lighting readback mismatch in slot {i}")
        instruction = env.cfg.task_text(env, i)
        if instruction != case["instruction"]:
            raise RuntimeError(f"Instruction readback mismatch in slot {i}")
        vectors = {
            "object_position": {k: (d.root_pos_w[i] - origins[i]).tolist() for k, d in objects.items()},
            "object_quat_wxyz": {k: d.root_quat_w[i].tolist() for k, d in objects.items()},
            "object_lin_vel": {k: d.root_lin_vel_w[i].tolist() for k, d in objects.items()},
            "object_ang_vel": {k: d.root_ang_vel_w[i].tolist() for k, d in objects.items()},
        }
        q, dq = robot.joint_pos[i].tolist(), robot.joint_vel[i].tolist()
        values = q + dq + [x for group in vectors.values() for v in group.values() for x in v]
        if len(q) != 9 or len(dq) != 9 or not all(math.isfinite(v) for v in values):
            raise RuntimeError(f"Invalid House Assembly state in slot {i}")
        states.append(dict(joint_pos=q, joint_vel=dq, lighting=lighting, light_color_rgb=color,
                           instruction=instruction, **vectors))
    return states


def reset_cases(
    env, cases: Sequence[Mapping], *, seed: int, warmup_steps: int = WARMUP_STEPS,
    on_step: Callable | None = None,
) -> list[dict]:
    """Reset every slot in order and return snapshots before/after common warmup.

    Pass warmup_steps=0 only for a separate pre-step diagnostic. on_step(env)
    runs after each physics step. This helper does not access camera buffers.
    """
    from simulator import FRANKA_JOINT_NAMES

    if len(cases) != env.num_envs or not cases:
        raise ValueError("Provide exactly one case per environment slot")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("A nonnegative 32-bit seed is required")
    if type(warmup_steps) is not int or warmup_steps not in (0, WARMUP_STEPS):
        raise ValueError("Use five common home steps or zero for a pre-step diagnostic")
    if env.cfg.decimation != 1:
        raise ValueError("House Assembly requires one physics step per control action")
    robot = env.scene["robot"].data
    if list(robot.joint_names) != list(FRANKA_JOINT_NAMES):
        raise RuntimeError("Unexpected Franka joint order")
    _fixed_reset(env, cases, seed)
    reset_stability_counter(env)
    initial = _snapshot(env, cases)
    for i, state in enumerate(initial):
        for name in _BLOCKS:
            xy = cases[i][name.split("_")[0] + "_xy"]
            default = env.scene[name].data.default_root_state[i].tolist()
            if math.dist(state["object_position"][name], [*xy, default[2]]) > 5e-5:
                raise RuntimeError(f"{name} reset position mismatch in slot {i}")
            quat = state["object_quat_wxyz"][name]
            if min(math.dist(quat, [s*v for v in default[3:7]]) for s in (-1, 1)) > 5e-5:
                raise RuntimeError(f"{name} reset orientation mismatch in slot {i}")
        if (math.dist(state["joint_pos"], robot.default_joint_pos[i].tolist()) > 1e-5
                or math.dist(state["joint_vel"], robot.default_joint_vel[i].tolist()) > 1e-5):
            raise RuntimeError(f"Joint reset mismatch in slot {i}")
    hold = home_action(env)
    for _ in range(warmup_steps):
        _, _, terminated, truncated, _ = env.step(hold)
        if (terminated | truncated).any().item():
            raise RuntimeError("Unexpected episode termination during House Assembly warmup")
        if on_step is not None:
            on_step(env)
    reset_stability_counter(env)
    return [
        dict(state, seed=seed, reset=initial[i], warmup_steps=warmup_steps,
             warmup_action=hold[i].tolist() if warmup_steps else None)
        for i, state in enumerate(_snapshot(env, cases))
    ]


def reset_case(
    env, case: Mapping, *, seed: int, warmup_steps: int = WARMUP_STEPS, on_step: Callable | None = None,
) -> dict:
    """Single-slot convenience wrapper for fixed paired evaluation."""
    return reset_cases(env, [case], seed=seed, warmup_steps=warmup_steps, on_step=on_step)[0]
