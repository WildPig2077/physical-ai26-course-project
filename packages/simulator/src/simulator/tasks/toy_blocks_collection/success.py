"""Box-frame test shared by the task termination and the scripted recorder."""

import torch
from isaaclab.utils.math import quat_apply_inverse

# Open intervals (m) in the current box frame, matching eval/toy_blocks_collection_eval.py.
X_RANGE = (-0.1425, 0.1332)
Y_RANGE = (-0.0959, 0.0932)
Z_RANGE = (0.0, 0.11)


def blocks_in_box(
    env,
    block_names: tuple[str, ...],
    box_name: str,
    x_range: tuple[float, float] = X_RANGE,
    y_range: tuple[float, float] = Y_RANGE,
    z_range: tuple[float, float] = Z_RANGE,
) -> torch.Tensor:
    """Return one result per environment, testing only the supplied block roots."""
    box = env.scene[box_name].data
    inside = torch.ones(env.num_envs, dtype=torch.bool, device=env.device)
    for name in block_names:
        delta = env.scene[name].data.root_pos_w - box.root_pos_w
        offset = quat_apply_inverse(box.root_quat_w, delta)
        for axis, (low, high) in enumerate((x_range, y_range, z_range)):
            inside &= (offset[:, axis] > low) & (offset[:, axis] < high)
    return inside


def legacy_mask(env, block_names: tuple[str, ...], box_name: str) -> torch.Tensor:
    """Reproduce the former world-axis test for audits only, including its float operation order."""
    origins = env.scene.env_origins
    box = env.scene[box_name].data.root_pos_w - origins
    inside = torch.ones(env.num_envs, dtype=torch.bool, device=env.device)
    for name in block_names:
        pos = env.scene[name].data.root_pos_w - origins
        for axis, radius in enumerate((0.12, 0.12, 0.08)):
            inside &= (pos[:, axis] > box[:, axis] - radius) & (pos[:, axis] < box[:, axis] + radius)
    return inside
