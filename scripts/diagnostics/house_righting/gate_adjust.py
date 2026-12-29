"""One bounded J1/J3 command correction. Evaluation-only, 60 Hz.

Measure once at the first unsuccessful, contact-free gate check. During the
original wait only, add a finite pulse to the command while keeping nominal
task-space references intact. Stop immediately when the original gate opens,
a safety alarm occurs, or the original wait ends.
"""
import numpy as np
from scripts.diagnostics.house_righting import push as up

START = 174
LIMIT_RAD = .0036
ACCEL_TICKS = 13
GAIN = 1.5
BRAKE = -.75
J = [0, 2]


def pulse(q, ref, pose):
    """Return a bounded pair of additive offsets and its static clearance audit."""
    reference = np.asarray(ref, dtype=float)
    residual = reference[J] - np.asarray(q, dtype=float)[J]
    delta = np.clip(GAIN * residual, -LIMIT_RAD, LIMIT_RAD)
    targets = np.tile(reference, (2, 1))
    targets[:, J] += np.array([[1.], [BRAKE]]) * delta
    if not np.isfinite(targets).all():
        raise ValueError("Invalid measured residual")
    # Test both targets with the original nominal 40 mm finger opening.
    _, shapes = up._hulls(np.column_stack((targets, np.full((2, 2), up.p.OPEN))))
    def separation(colour, z, half):
        center = np.r_[pose[colour+"_xy"], up.p.TABLE + z]
        axes = up._axes(pose[colour+"_yaw_deg"])
        return float(1000*min(up._clearance(v, center, axes, np.array(half)) for v in shapes))
    table = float(1000*(min(v[:,:,2].min() for v in shapes) - up.p.TABLE))
    roof = separation("red", .017695, [.035356, .017678, .017695])
    bridge = separation("green", .019277, [.032129, .019278, .019277])
    limits = np.minimum(targets-up.p.arm._LOW, up.p.arm._HIGH-targets).min()
    ok = table >= 24. and min(roof, bridge) >= 5. and limits > 1e-5
    return dict(residual_rad=residual.tolist(), delta_rad=(delta if ok else np.zeros(2)).tolist(),
                safe=bool(ok), clearance_mm=[table, roof, bridge])


def adjust(cmd, data, current):
    """current is the number of physical steps already taken."""
    if current < START or current >= up.GATE_END:
        raise ValueError("Unexpected correction outside the gate wait")
    out = cmd.copy()
    delta = np.asarray(data["delta_rad"])
    if not np.isfinite(delta).all() or (abs(delta) > LIMIT_RAD).any() or delta.shape != (2,):
        raise ValueError("Unsafe J1/J3 correction")
    out[J] += (1. if current < START + ACCEL_TICKS else BRAKE) * delta
    if not ((out[:7] > up.p.arm._LOW) & (out[:7] < up.p.arm._HIGH)).all():
        raise ValueError("Correction outside joint limit")
    return out
