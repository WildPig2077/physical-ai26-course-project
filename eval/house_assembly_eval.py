"""Standalone evaluation task for Advanced Level House Assembly.

Passed directly to ``scripts/rollout.py --task eval/house_assembly_eval.py``.
Random sampling uses the original, asymmetric XY windows. This is a separate
protocol from the frozen-case paired evaluator. The rollout caller supplies
the environment seed before construction.
"""

from __future__ import annotations

import gymnasium as gym
from isaaclab.utils import configclass

from simulator.tasks.house_assembly.house_assembly_env_cfg import HouseAssemblyEnvCfg


@configclass
class HouseAssemblyEvalEnvCfg(HouseAssemblyEnvCfg):
    """Random locations with equiprobable name/color references."""

    reference_weights: dict[str, float] = {"name": 0.5, "color": 0.5}

    # Add these offsets to the task defaults. X windows are 3.245–3.525 m
    # for green and 3.195–3.475 m for red, so red-minus-green spans
    # -0.33 to +0.23 m. Both Y windows are 0.78–0.94 m.
    green_xy_range: tuple[tuple[float, float], tuple[float, float]] = ((-0.05, 0.23), (-0.08, 0.08))
    red_xy_range: tuple[tuple[float, float], tuple[float, float]] = ((-0.23, 0.05), (-0.08, 0.08))
    min_object_distance: float = 0.10


TASK_ID = "Advanced-HouseAssembly-Eval-v0"

gym.register(
    id=TASK_ID,
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={"env_cfg_entry_point": f"{__name__}:HouseAssemblyEvalEnvCfg"},
)
