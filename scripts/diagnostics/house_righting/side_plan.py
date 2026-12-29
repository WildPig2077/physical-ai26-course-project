"""Optional finger-clearance recovery for the +3 mm E vision push.

Roll about the roof long axis. Keep the active pad lower edge and the
innermost projected face at their original nominal locations. The other
finger rises without moving the object, changing push direction, slowing the
gate clock or modifying the conservative swept-roof box.
"""
from __future__ import annotations

import numpy as np

from scripts.diagnostics.house_righting import push as up, raised_push

p = up.p


def geometry(q9, meta):
    """Keep the original face reference in world space while the wrist moves."""
    m = up.geometry(q9, meta)
    if "face_shift_mm" in meta:
        m[:, 5] += meta["face_shift_mm"]
    return m


def _tilt(paths, d, deg):
    # Start rotating at approach step 49, and level out after 78 withdrawal
    # steps. The complete descent tip, gate and push share one hand attitude.
    angle = np.deg2rad(deg) * np.r_[np.zeros(48), p.ease(96)[:, 0], np.ones(30+72),
                                     np.tile(np.r_[np.ones(78), 1-p.ease(96)[:, 0]], 2)]
    c, s = np.cos(angle), np.sin(angle)
    z = np.array([0., 0., 1.])
    matrix = (np.eye(3) + (c-1)[:, None, None]*(np.outer(d,d)+np.outer(z,z))
              + s[:, None, None]*(np.outer(d,z)-np.outer(z,d)))
    y = p.OPEN + up._FINGER[:, 1]
    h = .0584 + up._FINGER[:, 2]
    dy = y.min() - (c[:, None]*y - s[:, None]*h).min(1)
    dz = (s[:, None]*y + c[:, None]*h).max(1) - h.max()
    shift = dy[:, None]*d + dz[:, None]*z
    keys = ("approach", "push", "exit", "cancel")
    q = np.vstack([paths[k] for k in keys])
    pos, R = p.arm.forward(q)
    target = pos + shift @ up._BASE
    orientation = up._BASE.T @ matrix @ up._BASE @ R
    solved, error = _solve(q, target, orientation)
    return dict(zip(keys, np.split(solved, [174, 246, 420]))), shift[173], dy[173], error


def _solve(q, target, orientation):
    solved = p.arm.decode(q, target, orientation)
    result, R = p.arm.forward(solved)
    error = float(np.linalg.norm(result-target, axis=1).max())
    if (not np.isfinite(solved).all() or error > 1e-6
            or np.linalg.norm(R-orientation, axis=(1, 2)).max() > 1e-5):
        raise ValueError("Tilt IK residual")
    return solved, error


def _check(q0, paths, red, d, green, green_yaw):
    chain = np.vstack((q0[:7], paths["approach"], paths["push"], paths["exit"]))
    cancel = np.vstack((paths["approach"][-1], paths["cancel"]))
    q = np.vstack((chain, cancel))
    rate = np.maximum(abs(np.diff(chain, axis=0)).max(0), abs(np.diff(cancel, axis=0)).max(0))*60
    margin = np.minimum(q-p.arm._LOW, p.arm._HIGH-q).min()
    if not np.isfinite(q).all() or margin <= 1e-5 or (rate > p.LIMIT).any():
        raise ValueError("Tilt joint or speed limit")
    _, hulls = up._hulls(np.column_stack((q, np.full((len(q), 2), p.OPEN))))
    floor = 1e3*(min(v[:, :, 2].min() for v in hulls)-p.TABLE)
    axes = np.array([[d[1], -d[0], 0.], d, [0., 0., 1.]])
    roof = np.r_[red, p.TABLE+.017695]
    before = 1e3*min(up._clearance(v[:175], roof, axes, np.array([.035356, .017678, .017695]))
                     for v in hulls)
    bridge = np.r_[green, p.TABLE+.019277]
    bridge_axes = up._axes(green_yaw)
    half = np.array([.032129, .019278, .019277])
    clearance = 1e3*min(up._clearance(v, bridge, bridge_axes, half) for v in hulls)
    if not (floor >= 24. and before >= 5. and clearance >= 5.):
        raise ValueError(f"Tilt clearance {floor:.3f}/{before:.3f}/{clearance:.3f}")
    return dict(tool_table_mm=float(floor), prepush_roof_mm=float(before),
                tool_bridge_mm=float(clearance), peak_rad_s=rate.tolist(),
                min_joint_margin_deg=float(np.degrees(margin)))


def _candidate(q0, paths, meta, red, green, green_yaw, deg):
    d = np.r_[meta["ridge_dir_xy"], 0.]
    move, shift, dy, error = _tilt(paths, d, deg)
    _check(q0, move, red, d, green, green_yaw)
    # Reproduce raised_push.path's +3 mm blend only after the base checks.
    before = np.vstack((move["push"], move["exit"][:30]))
    pos, R = p.arm.forward(before)
    pos[:, 2:] += .003*np.vstack((p.ease(18), np.ones((54, 1)), 1-p.ease(30)))
    after, lift_error = _solve(before, pos, R)
    move["push"] = after[:72]
    move["exit"][:30] = after[72:]
    stats = _check(q0, move, red, d, green, green_yaw)
    plan = dict(meta, **stats)
    plan.update(ok=True, violations=[], tilt_deg=deg, face_shift_mm=float(1000*dy),
                original_violations=meta["violations"], original_tool_bridge_mm=meta["tool_bridge_mm"],
                palm_start_m=(meta["palm_start_m"] + shift).tolist(),
                palm_end_m=(meta["palm_end_m"] + shift + [0., 0., .003]).tolist(),
                ik_error_um=1e6*max(error, lift_error))
    return move, plan


def path(q0, red_xy, red_yaw_deg, roll_deg=-90, green_xy=None, green_yaw_deg=0., *, raise_mm=3):
    paths, plan = raised_push.path(q0, red_xy, red_yaw_deg, roll_deg, green_xy, green_yaw_deg,
                                    raise_mm=raise_mm)
    # A rejection during the raised path's second clearance check already
    # includes the lift. Never feed it to a routine that adds a second lift.
    if (raise_mm != 3 or "ik_error_um" in plan or plan["violations"] != ["tool_bridge"]
            or not plan["roof_bridge_mm"] >= 5.):
        return paths, plan
    for deg in (12., 14., 16.):
        try:
            return _candidate(q0, paths, plan, red_xy, green_xy, green_yaw_deg, deg)
        except ValueError:
            continue
    return paths, plan
