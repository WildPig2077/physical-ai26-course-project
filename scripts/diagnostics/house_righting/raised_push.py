"""Height-only intervention on a copy of the E development push.

Keep the original trajectory, safety gate and timing until the gate passes.
Raise the two fingers by 2, 3 or 4 mm over the first 18 horizontal commands, sustain
that offset, then blend it out over the first 30 withdrawal commands.
The desired offset is not a measured point or contact height.
"""
import numpy as np
from . import push as base

p = base.p


def path(q0, red_xy, red_yaw_deg, roll_deg=-90, green_xy=None, green_yaw_deg=0., *, raise_mm=2):
    if type(raise_mm) is not int or raise_mm not in (0, 2, 3, 4):
        raise ValueError("Invalid push height offset")
    paths,meta = base.path(q0,red_xy,red_yaw_deg,roll_deg,green_xy,green_yaw_deg)
    if raise_mm == 0:
        return paths,meta
    lift_m = raise_mm / 1000.
    meta["push_raise_mm"] = 1000*lift_m
    if not meta["ok"]:
        return paths,meta
    count = len(paths["push"])
    before = np.vstack((paths["push"],paths["exit"][:30]))
    dz = lift_m*np.vstack((p.ease(18),np.ones((count-18,1)),1-p.ease(30)))
    pos,R = p.arm.forward(before)
    pos[:,2:] += dz
    after = p.arm.decode(before,pos,R)
    actual,orientation = p.arm.forward(after)
    error = np.linalg.norm(actual-pos,axis=1).max()
    if (not np.isfinite(after).all() or error > 1e-6 or
            np.linalg.norm(orientation-R,axis=(1,2)).max()>1e-5):
        raise ValueError("Raised path IK residual")
    paths["push"] = after[:count]
    paths["exit"][:30] = after[count:]
    chain = np.vstack((q0[:7],paths["approach"],paths["push"],paths["exit"]))
    cancel = np.vstack((paths["approach"][-1],paths["cancel"]))
    q = np.vstack((chain,cancel))
    margin = np.minimum(q-p.arm._LOW,p.arm._HIGH-q).min()
    rate = np.maximum(abs(np.diff(chain,axis=0)).max(0),abs(np.diff(cancel,axis=0)).max(0))*60
    if margin<=1e-5 or (rate>p.LIMIT).any():
        raise ValueError("Raised path joint or rate limit")
    _, hulls = base._hulls(np.column_stack((q,np.full((len(q),2),p.OPEN))))
    floor = 1e3*(min(v[:,:,2].min() for v in hulls)-p.TABLE)
    bridge = np.r_[green_xy,p.TABLE+.019277]
    axes = base._axes(green_yaw_deg)
    half = np.array([.032129,.019278,.019277])
    clearance = 1e3*min(base._clearance(v,bridge,axes,half) for v in hulls)
    if floor<24.:
        meta["violations"].append("table")
    if clearance<5.:
        meta["violations"].append("tool_bridge")
    meta["palm_end_m"][2] += lift_m
    meta.update(ok=not meta["violations"],tool_table_mm=float(floor),tool_bridge_mm=float(clearance),
                peak_rad_s=rate.tolist(),min_joint_margin_deg=float(np.degrees(margin)),
                ik_error_um=float(error*1e6))
    return paths,meta
