"""Kinematic constants and quintic interpolation for an open-hand nudge."""
from __future__ import annotations

import numpy as np
from scripts.advanced import house_visual_il as arm  # re-export for the push and tracking kernels
from scripts.diagnostics.house_xy_yaw_ik import SEEDS as SEEDS, rotation as rotation

__all__ = ("arm", "rotation", "SEEDS", "TABLE", "LIMIT", "TOOL", "HEIGHT", "RIDGE", "OPEN", "GAP", "TRAVEL", "RAISE", "ease")

TABLE = .364
LIMIT = np.array([2.175]*4 + [2.61]*3)
TOOL = .058400 + .053849  # Palm to lowest cooked collision vertex.
HEIGHT = .029              # Nominal lowest point above the table.
RIDGE = .017678            # From fallen OBB center toward +Y.
OPEN = .040                # Distance of each finger frame from the mid-plane.
GAP = .010
TRAVEL = .020
RAISE = .080


def ease(n):
    u = np.arange(1, n+1) / n
    return (u**3 * (10 - 15*u + 6*u**2))[:, None]
