"""One bounded lateral brake before the fixed v4 opening, at 60 Hz.

Call after follow-up step 628, i.e. at total step 1068 after the E handoff.
Consumes only the original v4 commands and two measured arm joint samples.
All times are 1-based completed steps. No changes to the original score.
"""
from __future__ import annotations

import numpy as np

from scripts.diagnostics import house_yaw_commands as yaw

EARLY, DECIDE, END = 624, 628, 640
# Half the nominal difference of the two widths (mm), an engineering scale,
# not actual clearance. The poses may be offset, tilted and misaligned.
MARGIN_MM = (38.554 - 35.390) / 2
MAX_MM = 2 * MARGIN_MM


def _arm(q):
    q = np.asarray(q, dtype=float)
    if q.shape not in ((7,), (9,)) or not np.isfinite(q).all():
        raise ValueError("Expected one finite Franka joint sample")
    return q[:7]


def adjust(commands, q624, q628):
    """Return a new 775x8 float32 plan and JSON evidence. Never alter the input."""
    base = np.asarray(commands)
    if (base.dtype != np.float32 or base.shape != (775, 8)
            or not np.isfinite(base).all() or not (base[EARLY-1:END, 7] == -1).all()
            or base[END, 7] != 1):
        raise ValueError("Expected v4 commands, holding until 640 and opening at 641")
    q = base[:, :7].astype(float)
    snap = np.vstack([_arm(q624), _arm(q628), q[EARLY-1], q[DECIDE-1]])
    xy = yaw._geometry(snap)[0][:, :2]
    velocity = ((xy[1] - xy[0]) - (xy[3] - xy[2])) / ((DECIDE-EARLY)*yaw.DT)
    drift = velocity * ((END-DECIDE)*yaw.DT) * 1000
    length = float(np.linalg.norm(drift))
    info = dict(version=1, decision=DECIDE, applied=False, drift_mm=length,
                residual_xy_mm_s=(1000*velocity).tolist(), brake_xy_mm=[0., 0.])
    if length <= MARGIN_MM:
        return base.copy(), dict(info, reason="within_margin")
    brake = -drift * min(1., MAX_MM / length)
    # C2 pulse, zero position, velocity and acceleration at both ends.
    ix = np.arange(DECIDE, END-1)
    u = (ix + 1 - DECIDE) / (END - DECIDE)
    weight = (4*u*(1-u))**3
    p, rot = yaw.arm.forward(q[ix])
    # W = (3.3 - base_y, .35 + base_x). Hold Z and orientation at every row.
    p[:, :2] += weight[:, None] * np.array([brake[1], -brake[0]]) / 1000
    cmd = base.copy()
    cmd[ix, :7] = yaw.arm.decode(q[ix], p, rot)
    trial = cmd[DECIDE-1:END, :7].astype(float)
    check_pos, check_rot = yaw.arm.forward(trial[1:-1])
    if (not np.isfinite(trial).all() or np.any(trial <= yaw.arm._LOW + 1e-6)
            or np.any(trial >= yaw.arm._HIGH - 1e-6)
            or np.any(np.abs(np.diff(trial, axis=0)) > yaw.RATES*yaw.DT)
            or np.max(np.abs(p - check_pos)) > 1e-6
            or np.max(np.abs(rot - check_rot)) > 1e-5):
        return base.copy(), dict(info, reason="command_guard")
    return cmd, dict(info, applied=True, reason="brake", brake_xy_mm=brake.tolist())
