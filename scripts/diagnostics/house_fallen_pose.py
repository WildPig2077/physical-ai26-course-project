"""Tabletop starts for independent free-settling diagnostics, in metres and degrees.

X is the directed span or base, Z points toward flat top or roof ridge, Y=Z cross X.
Left/right mean the negative/positive local X side of the roof or Y side of the
bridge touches the table. These signs label the asset, not camera left/right.
"""

from functools import lru_cache
from pathlib import Path
import re

import numpy as np

from scripts.diagnostics import house_xy_yaw_reset as reset


MODES = ("red_left", "red_right", "red_ridge", "green_left", "green_right", "green_upside_down")
GAP_M = 1e-6  # one micrometre for float32 reset rounding
# Matches success.py. Each tuple is root-local center, X, Z, upright quaternion.
_A = 2**-0.5
FRAME = {
    "red_block": (
        (-0.019756, 0.004291, 0.000128),
        (-_A, -_A, 0.0),
        (-_A, _A, 0.0),
        (0.270598, -0.270598, 0.653281, 0.653281),
    ),
    "green_block": (
        (0.015462, 0.005959, 0.001876),
        (0.0, 0.0, 1.0),
        (-0.9483661, -0.31717777, 0.0),
        (0.697919, -0.113615, 0.697919, -0.113615),
    ),
}


@lru_cache(maxsize=2)
def _vertices(block):
    """USD mesh coordinates times retained root scale. Reset replaces the root rotation."""
    if block == "red_block":
        # Triangle.usd /triangle_prism/Plane_001/Plane_001 convex hull.
        # The pilot neglects a 2.98 nm child translation. The 1 um guard covers
        # this plus float32 rounding. The optional composed USD test checks both.
        raw = [
            (x, y, z)
            for x, y in ((-1.2902433, -1.3283744), (-1.2902433, 0.6716256), (0.70975673, 0.6716256))
            for z in (-0.70267093, 0.7129061)
        ]
        return np.array(raw, np.float32).astype(float) * float(np.float32(0.025))
    if block != "green_block":
        raise ValueError("Unknown block")
    root = Path(reset.__file__).resolve().parents[2]
    path = root / "packages/simulator/assets/scenes/living_room/objects/Bridge/BridgeCompound.usda"
    data = path.read_text(encoding="utf8")
    sets = re.findall(r"point3f\[\] points = \[([^\]]+)\]", data)
    pts = np.fromstring(",".join(sets).replace("(", "").replace(")", ""), sep=",", dtype=np.float32)
    if len(sets) != 8 or pts.size != 173 * 3:
        raise ValueError("Verify changed BridgeCompound USD before use")
    return pts.astype(float).reshape(-1, 3) * 0.07


def world_vertices(block, pos, quat):
    return np.asarray(pos, dtype=float) + reset.apply(reset.unit(quat), _vertices(block))


def target(mode, xy, yaw, table_z=0.364):
    """Keep the same directed X projection even when a 135-degree pitch reverses it."""
    if mode not in MODES + ("red_upright", "green_upright"):
        raise ValueError("Unknown fallen pose")
    block = mode.split("_")[0] + "_block"
    xy = np.asarray(xy, dtype=float)
    if xy.shape != (2,) or not np.isfinite(np.r_[xy, yaw, table_z]).all():
        raise ValueError("Expected finite XY, yaw and table height")
    center, x, z, nominal = FRAME[block]
    pitch = {"red_left": -135.0, "red_right": 135.0}.get(mode, 0.0)
    roll = {"red_ridge": 180.0, "green_left": 90.0, "green_right": -90.0, "green_upside_down": 180.0}.get(
        mode, 0.0
    )
    goal = reset.target(xy, yaw + (180.0 if pitch else 0.0), roll, 0.0, nominal, center, x)
    q = reset.unit(goal["quat_wxyz"])
    if pitch:
        width = reset.apply(q, np.cross(z, x))
        q = reset.mul(reset.rotation(width, pitch), q)
    offset = reset.apply(q, center)
    low = world_vertices(block, -offset, q)[:, 2].min()
    xyz = np.r_[xy, table_z + GAP_M - low]
    return dict(
        mode=mode,
        block=block,
        center_m=xyz.tolist(),
        root_m=(xyz - offset).tolist(),
        quat_wxyz=q.tolist(),
        yaw_deg=float(yaw),
        roll_deg=roll,
        pitch_deg=pitch,
        table_z=float(table_z),
        initial_gap_mm=GAP_M * 1000,
    )


def errors(goal, pos, quat):
    """Signed bottom gap is a vertex measurement, not a solver contact or support force."""
    block = goal["block"]
    center, x, z, _ = FRAME[block]
    q = reset.unit(quat)
    up = reset.apply(q, z) / np.linalg.norm(z)
    low = world_vertices(block, pos, q)[:, 2].min()
    return dict(
        **reset.errors(goal, pos, q, center, x),
        bottom_gap_mm=float(1000 * (low - goal["table_z"])),
        tilt_deg=float(np.degrees(np.arccos(np.clip(up[2], -1.0, 1.0)))),
        up_z=float(up[2]),
        long_z=float(reset.apply(q, x)[2]),
        width_z=float(reset.apply(q, np.cross(z, x))[2]),
    )
