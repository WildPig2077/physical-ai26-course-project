"""Experimental step-236 retry for a flat slide or partial loss of pad coverage.

Reuse the lift experiment's image, reach and clearance vetoes. A nearly flat
roof can be re-centred with the same open pad for a longer stroke. No additional
frames, controller overrides, change of clock, or object-state feedback.
"""
from __future__ import annotations

import numpy as np

from . import early_lift as lift, push, side_plan

p = push.p
ALIGN, PRESS, RISE = 30, 44, 26
GAP_MM = 2.
STROKE_MM = 29.  # Same travel beyond the ridge as the original 20 + 9 mm.


def _reference(before, length, home, u, pivot, psi):
    origin, R = p.arm.forward(before[None])
    palm = 1000 * (origin[0] @ push._BASE.T + [3.3, .35, .28])
    goal = np.r_[pivot + (lift.HEIGHT_MM+GAP_MM-1000*p.OPEN)*u,
                 1000*(p.TABLE+p.TOOL)+32.5]
    end = goal + np.r_[-(GAP_MM+STROKE_MM)*u, 2.]
    # Align while relieving pressure, retry and lift clear before going home.
    align = p.ease(ALIGN)
    world = np.vstack((palm + align*(goal-palm), goal + p.ease(PRESS)*(end-goal),
                       end + p.ease(RISE)*[0., 0., 40.]))
    phi = psi*np.r_[align[:, 0], np.ones(PRESS+RISE)]
    rot = np.tile(np.eye(3), (len(phi), 1, 1))
    rot[:, 0, 0] = rot[:, 1, 1] = np.cos(phi)
    rot[:, 1, 0] = np.sin(phi)
    rot[:, 0, 1] = -np.sin(phi)
    target = (world*.001 - [3.3, .35, .28]) @ push._BASE
    seed = np.tile(before, (len(phi), 1))
    seed[:, 6] -= phi
    arm, err = side_plan._solve(seed, target, rot @ R)
    go = arm[-1] + p.ease(length-len(arm)-30)*(home-arm[-1])
    return np.vstack((arm, push._shape(go, arm[-1]))), err


def _check(q9, before, arm, u, pivot, initial, active):
    rates = abs(np.diff(np.vstack((before, arm)), axis=0)).max(0)*60
    rates = np.maximum(rates, abs(arm[0]-q9[:7])*60)
    q = np.vstack((q9, np.column_stack([arm, np.full((len(arm), 2), p.OPEN)])))
    swept = np.vstack((q, .5*(q[1:]+q[:-1])))
    margin = np.minimum(swept[:, :7]-p.arm._LOW, p.arm._HIGH-swept[:, :7]).min()
    if margin <= 1e-5 or (rates > p.LIMIT).any():
        raise ValueError("joint limit")
    xyz, hulls = push._hulls(swept)
    floor = 1000*(min(h[:, :, 2].min() for h in hulls)-p.TABLE)
    green = np.r_[initial["green_xy"], p.TABLE+.019277]
    axes = push._axes(initial["green_yaw_deg"])
    box = np.array([.032129, .019278, .019277])
    tool = 1000*min(push._clearance(h, green, axes, box) for h in hulls)
    # Bound every seated yaw/roll by a disk. Require 5 mm clear of the
    # bridge for unlimited slip along the new stroke and 10 mm transverse
    # pivot drift on either side. This does not predict dynamic clearance.
    cross = np.array([u[1], -u[0]])
    radius = np.hypot(lift.HALF_LENGTH_MM, max(lift.HEIGHT_MM, lift.WIDTH_MM))
    roof = (abs((pivot-1000*green[:2]) @ cross) - radius - lift.SLIDE_MM
            - 1000*abs(axes[:2, :2] @ cross) @ box[:2])
    # Same palm-advance reserve as v1, accumulated so retreat cannot erase
    # earlier slip. A projected far corner would count rotation of an
    # unloaded pad edge as translation of the central ridge.
    advance = np.maximum(0., 1000*((xyz[:, :2]-xyz[0, :2]) @ (-u)))
    interleaved = np.empty_like(advance)
    interleaved[::2], interleaved[1::2] = advance[:len(q)], advance[len(q):]
    running = np.maximum.accumulate(interleaved)
    slip = np.r_[running[::2], running[1::2]]
    passive = []
    for h in (hulls[int(active=="left")], hulls[2]):
        horizontal = ((h[:, :, :2]*1000-pivot) @ (-u)).min(1)-lift.WIDTH_MM-slip
        vertical = (h[:, :, 2].min(1)-p.TABLE)*1000-np.hypot(lift.HEIGHT_MM, lift.WIDTH_MM)
        passive.append(np.maximum(horizontal, vertical).min())
    if not (floor >= 24. and min(tool, roof, *passive) >= 5.):
        raise ValueError(f"clearance {floor:.3f}/{tool:.3f}/{roof:.3f}/{min(passive):.3f}")
    return dict(joint_margin_deg=float(np.degrees(margin)), max_rate_ratio=float((rates/p.LIMIT).max()),
                floor_mm=float(floor), tool_bridge_mm=float(tool), nominal_roof_gap_mm=float(roof),
                passive_nominal_mm=float(min(passive)))


def _lower_edge_miss(q9, active, u, pivot):
    """How far the ridge misses the two distal inner corners, in mm.

    The four inner hull vertices span the pad, but the two nearest the
    table form a narrower edge. Only treat partial coverage as a slip.
    """
    pad = (abs(push._FINGER[:, 1]) < .00015) & (push._FINGER[:, 2] > .050)
    lower = pad & (push._FINGER[:, 2] > .053)
    finger = push._hulls(q9)[1][int(active == "right")][0]
    x = (1000*finger[:, :2]-pivot) @ [u[1], -u[0]]
    if not x[pad].min() <= 0. <= x[pad].max():
        return 0.
    return float(max(x[lower].min(), -x[lower].max(), 0.))


def choose(stroke, leave, offset, q9, plan, initial, rgb, camera):
    _, _, event = lift.choose(stroke, leave, offset, q9, plan, initial, rgb, camera)
    if not event["applied"]:
        return stroke, leave, event
    obs = event["observation"]
    info = {k:event[k] for k in ("observation", "slide_mm", "z_mm", "face_mm")}
    psi = np.radians(obs["yaw_change_deg"])
    u = push._axes(obs["yaw_change_deg"])[:2,:2].T @ plan["ridge_dir_xy"]
    a = np.radians(obs["turn_deg"])
    pivot = np.asarray(obs["xy_mm"]) + .5*u*(-lift.HEIGHT_MM*np.cos(a)+lift.WIDTH_MM*np.sin(a))
    if obs["low_deg"] > 0. or obs["high_deg"] > lift.roof_observer.BALANCE_DEG/4:
        # lift.choose already requires excess slip, less than half the
        # balance angle, an open hand near the face and a safe alternative.
        miss = _lower_edge_miss(q9, plan["active"], u, pivot)
        if not (obs["low_deg"] > 0. and miss > 0.):
            return stroke, leave, dict(info, applied=False, reason="already_turning")
        info["lower_edge_miss_mm"] = miss
    if plan.get("tilt_deg", 0.) or abs(obs["yaw_change_deg"]) > 30.:
        return stroke, leave, dict(info, applied=False, reason="unsupported_attitude")
    n = len(stroke)-offset
    before = stroke[offset-1]
    try:
        arm, err = _reference(before, n+len(leave), leave[-1], u, pivot, psi)
        checks = _check(q9, before, arm, u, pivot, initial, plan["active"])
    except (ValueError, np.linalg.LinAlgError) as exc:
        return stroke, leave, dict(info, applied=False, reason="reseat_rejected", error=str(exc))
    return np.vstack((stroke[:offset], arm[:n])), arm[n:], dict(
        info, applied=True, reason="ridge_reseat", ik_um=float(1e6*err),
        stroke_mm=STROKE_MM, yaw_deg=obs["yaw_change_deg"], **checks)
