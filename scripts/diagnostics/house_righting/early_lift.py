"""Optional single-push experiment. Raise a sliding roof's active pad at step 236.

Only the front RGB, calibration, initial visual estimate and measured joints
enter the decision. A seated prism and one lower pivot edge are approximations.
Clearances are predictions, not contact or task-success measurements.
"""
from __future__ import annotations

import numpy as np

from scripts.diagnostics.house_righting import push, roof_observer, side_plan

p = push.p
STEP = 236
WIDTH_MM, HEIGHT_MM, HALF_LENGTH_MM = 35.390, 35.356, 35.355
MAX_RISE_MM = 2.
SLIDE_MM = 10.  # The original push.path swept-roof allowance.


def skipped():
    return dict(applied=False, reason="not_single_push")


def _near_face(finger, pivot, u, angle):
    """Normal distance to the triangular face, including its central ridge."""
    x = (finger[:, :2] - pivot) @ [u[1], -u[0]]
    y = (finger[:, :2] - pivot) @ u
    j, k = np.nonzero((x[:, None] > 0) & (x[None, :] < 0))
    w = (x[j] / (x[j]-x[k]))[:, None]
    v = np.column_stack((x, y, finger[:, 2] - 1000*p.TABLE))
    x, y, z = np.vstack((v, v[j] + w*(v[k]-v[j]))).T
    c, s = np.cos(angle), np.sin(angle)
    depth = z*c - y*s
    distance = y*c + z*s + abs(x)*HEIGHT_MM/HALF_LENGTH_MM - HEIGHT_MM
    band = distance[(depth >= 0) & (depth <= WIDTH_MM)]
    return float(band.min()) if len(band) else None


def _modify(stroke, leave, offset, q9, u, pivot, initial, height_mm, active):
    """Preserve target XY and attitude. Rejoin at withdrawal step 30."""
    n = len(stroke)-offset
    original = np.vstack([stroke[offset:], leave[:30]])
    target, rotation = p.arm.forward(original)
    ramp = min(12, n)
    delta = np.r_[p.ease(ramp)[:, 0], np.ones(n-ramp), 1-p.ease(30)[:, 0]]
    target[:, 2] += height_mm * .001 * delta
    arm, err = side_plan._solve(original.copy(), target, rotation)
    arm[-1] = original[-1]
    # Include unchanged reference points on both sides, plus measured start.
    joined = np.vstack((stroke[offset-1], arm, leave[30]))
    rate = abs(np.diff(joined, axis=0)).max(0)*60
    q = np.vstack((q9, np.column_stack([arm, np.full((len(arm), 2), p.OPEN)])))
    rate = np.maximum(rate, abs(q[1, :7]-q[0, :7])*60)
    swept = np.vstack((q, .5*(q[1:]+q[:-1])))
    margin = np.minimum(swept[:, :7]-p.arm._LOW, p.arm._HIGH-swept[:, :7]).min()
    if margin <= 1e-5 or (rate > p.LIMIT).any():
        raise ValueError("joint limit")
    xyz, hulls = push._hulls(swept)
    floor = 1000*(min(h[:, :, 2].min() for h in hulls)-p.TABLE)
    green = np.r_[initial["green_xy"], p.TABLE+.019277]
    axes = push._axes(initial["green_yaw_deg"])
    box = np.array([.032129, .019278, .019277])
    tool = 1000*min(push._clearance(h, green, axes, box) for h in hulls)
    # For a seated quarter turn, y*cos(a)-z*sin(a) lies in [-width,height].
    # Use that XY radius and reserve the remaining push for bottom slip.
    remain = np.linalg.norm(xyz[:n+1, :2]-xyz[0, :2], axis=1).max()*1000
    radius = np.hypot(HALF_LENGTH_MM, max(HEIGHT_MM, WIDTH_MM)) + np.hypot(32.129, 19.278)
    roof = np.linalg.norm(pivot-green[:2]*1000)-radius-remain
    passive = []
    for h in (hulls[int(active == "left")], hulls[2]):
        advance = np.maximum(0, 1000*((xyz[:, :2]-xyz[0, :2]) @ (-u)))
        horizontal = ((h[:, :, :2]*1000-pivot) @ (-u)).min(1)-WIDTH_MM-advance
        vertical = (h[:, :, 2].min(1)-p.TABLE)*1000-np.hypot(HEIGHT_MM, WIDTH_MM)
        passive.append(np.maximum(horizontal, vertical).min())
    if not (floor >= 24. and min(tool, roof, *passive) >= 5.):
        raise ValueError("clearance")
    result, withdrawal = stroke.copy(), leave.copy()
    result[offset:] = arm[:n]
    withdrawal[:29] = arm[n:-1]
    stats = dict(ik_um=float(err*1e6), joint_margin_deg=float(np.degrees(margin)),
                 max_rate_ratio=float((rate/p.LIMIT).max()), floor_mm=float(floor),
                 tool_bridge_mm=float(tool), nominal_roof_gap_mm=float(roof),
                 passive_nominal_mm=float(min(passive)), remaining_xy_mm=float(remain))
    return result, withdrawal, stats


def choose(stroke, leave, offset, q9, plan, initial, rgb, camera):
    """After STEP completed commands, only future references may change."""
    info = dict(applied=False, reason="uncertain")
    if (stroke.shape != (72, 7) or leave.shape != (174, 7) or type(offset) is not int
            or not STEP-push.GATE_END <= offset <= STEP-174):
        raise ValueError("Unexpected push clock")
    if np.shape(q9) != (9,) or not np.isfinite(q9).all() or plan["active"] not in ("left", "right"):
        raise ValueError("Invalid arm sample or active finger")
    cal = {k:camera[k] for k in ("pos_m", "quat_wxyz", "intrinsics")}
    start = {k:initial[k] for k in ("red_xy", "red_yaw_deg", "roll_deg")}
    try:
        obs = roof_observer.estimate_turn(rgb, **cal, **start)
    except (ValueError, np.linalg.LinAlgError):
        return stroke, leave, info
    info["observation"] = obs
    if (not obs["observed"] or obs["mean_edge_error_px"] > 1.5
            or obs["high_deg"]-obs["low_deg"] > 15.):
        return stroke, leave, info
    if obs["high_deg"] >= roof_observer.BALANCE_DEG/2:
        return stroke, leave, dict(info, reason="normal")
    a = np.radians(obs["turn_deg"])
    d = np.asarray(plan["ridge_dir_xy"])
    psi = np.radians(obs["yaw_change_deg"])
    c, s = np.cos(psi), np.sin(psi)
    u = np.array([[c, -s], [s, c]]) @ d
    pivot = np.asarray(obs["xy_mm"]) + .5*u*(-HEIGHT_MM*np.cos(a)+WIDTH_MM*np.sin(a))
    base = 1000*np.asarray(initial["red_xy"]) - .5*d*HEIGHT_MM
    slide = float((pivot-base) @ (-d))
    z = float(side_plan.geometry(q9, plan)[0, 0])
    info.update(slide_mm=slide, z_mm=z)
    if not slide > SLIDE_MM:
        return stroke, leave, dict(info, reason="within_slide")
    if not (24. <= z < WIDTH_MM and np.max(abs(np.asarray(q9)[7:]-p.OPEN)) < .001):
        return stroke, leave, dict(info, reason="out_of_reach")
    active = plan["active"]
    finger = push._hulls(q9)[1][int(active == "right")][0]*1000
    gap = _near_face(finger, pivot, u, a)
    info["face_mm"] = gap
    if gap is None or not abs(gap) <= 2.:
        return stroke, leave, dict(info, reason="distant")
    height = min(MAX_RISE_MM, .5*(WIDTH_MM-z))
    try:
        amended, withdrawal, checks = _modify(stroke, leave, offset, q9, u, pivot, initial, height, active)
    except (ValueError, np.linalg.LinAlgError) as exc:
        return stroke, leave, dict(info, reason="rejected", error=str(exc))
    return amended, withdrawal, dict(info, applied=True, reason="early_lift", lift_mm=height, **checks)
