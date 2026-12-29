"""Development-only J1/J3 velocity lead on top of the original gate pulse.

Use measured arm motion once at 174. Preserve all measured gate checks,
approach and push references, command rate, static margins and deadline.
"""
import numpy as np
from scripts.diagnostics.house_righting import gate_adjust as base

up, J, START = base.up, base.J, base.START
BRAKE_TICKS = up.GATE_END - START - base.ACCEL_TICKS
LEAD_TICKS = base.ACCEL_TICKS - BRAKE_TICKS
HORIZON_S = BRAKE_TICKS / 60


def pulse(q, ref, pose, qd):
    """Original correction plus short common-mode lead for outward drift."""
    q, ref, qd = (np.asarray(x, float) for x in (q, ref, qd))
    if q.shape != (9,) or ref.shape != (7,) or qd.shape != (9,) or not np.isfinite([*q,*ref,*qd]).all():
        raise ValueError("Expected finite measured q9, target q7 and measured qd9")
    data = base.pulse(q, ref, pose)
    delta = np.asarray(data["delta_rad"])
    xyz = up._hulls(np.stack([q, q+HORIZON_S*qd, np.r_[ref, q[7:]]]))[0]
    err = xyz[0,:2] - xyz[2,:2]
    outward = float(1000 * ((xyz[1,:2]-xyz[0,:2]) @ err) / max(np.linalg.norm(err), 1e-12))
    data.update(outward_mm=outward, lead_rad=0.)
    if (not data["safe"] or outward <= 2.0 or not np.all(abs(delta) == base.LIMIT_RAD)
            or delta[0] != delta[1] or not np.all(qd[J]*delta < 0)):
        return data
    # Lead the saturated pair together. Keep its differential command unchanged.
    lead = float(np.clip(-base.GAIN*HORIZON_S*qd[J].mean(), -base.LIMIT_RAD, base.LIMIT_RAD))
    target = ref.copy()
    target[J] += delta + lead
    if not ((target > up.p.arm._LOW + 1e-5) & (target < up.p.arm._HIGH - 1e-5)).all():
        return data
    _, hulls = up._hulls(np.r_[target, up.p.OPEN, up.p.OPEN])
    def gap(colour, z, half):
        center = np.r_[pose[colour+"_xy"], up.p.TABLE+z]
        axes = up._axes(pose[colour+"_yaw_deg"])
        return float(1000*min(up._clearance(h, center, axes, np.asarray(half)) for h in hulls))
    table = float(1000*(min(h[:,:,2].min() for h in hulls)-up.p.TABLE))
    roof = gap("red", .017695, [.035356,.017678,.017695])
    bridge = gap("green", .019277, [.032129,.019278,.019277])
    data["lead_clearance_mm"] = [table, roof, bridge]
    if table >= 24. and min(roof, bridge) >= 5.:
        data["lead_rad"] = lead
    return data


def adjust(cmd, data, current):
    out = base.adjust(cmd, data, current)
    lead = float(data["lead_rad"])
    if not np.isfinite(lead) or abs(lead) > base.LIMIT_RAD:
        raise ValueError("Unsafe extra lead")
    if lead and current < START + LEAD_TICKS:
        out[J] += lead
        if not ((out[:7] > up.p.arm._LOW) & (out[:7] < up.p.arm._HIGH)).all():
            raise ValueError("Lead outside joint limit")
    return out
