"""Image-only approach guard for the upright v4 handoff. Development use.

The measured 60 Hz finger travel is about 3.4 mm per unobstructed close tick.
A binary close/open pattern is an approximation, not an aperture command.
The nominal hull test is not a measurement of contact or tracking accuracy.
"""
import numpy as np

from scripts.diagnostics import house_xy_yaw_rollout as yaw, house_yaw_commands as planner
from scripts.diagnostics.house_righting import push

CLOSE = 215
BEGIN = CLOSE - 40
PRE = 4
PAD = .005


def margin(cmd, green, heading, narrow):
    """Project the convex hull below bridge top + 5 mm onto four XY axes.

    Use all vertex pairs, including every edge cut by the clipping plane.
    The bridge is conservatively filled. Returns a separating gap in mm.
    """
    width = np.full(CLOSE, .04)
    if narrow:
        width[BEGIN+PRE:] = .030
    _, parts = push._hulls(np.column_stack((cmd[:CLOSE,:7],width,width)))
    axes = push._axes(green["yaw_deg"])
    test = np.vstack((axes[:2],push._axes(heading)[:2]))
    half = np.array([.032129,.019278,.019277]) @ abs(axes @ test.T)
    box = np.r_[green["xy_m"],push.p.TABLE+.019277]
    best = np.inf
    for part in parts:
        z = part[:,:,2] - (box[2]+.019277+PAD)
        v = (part-box) @ test.T
        below = z[:,:,None] <= 0
        weight = np.divide(z[:,:,None], z[:,:,None]-z[:,None,:],
                           out=np.zeros((len(z),z.shape[1],z.shape[1])),
                           where=below & (z[:,None,:] > 0))
        cut = v[:,:,None,:]+weight[:,:,:,None]*(v[:,None,:,:]-v[:,:,None,:])
        lo = np.where(below[:,:,:,None],cut,np.inf).min((1,2))
        hi = np.where(below[:,:,:,None],cut,-np.inf).max((1,2))
        best = min(best, np.maximum(lo-half,-hi-half).max(1).min())
    if not np.isfinite(best):
        raise ValueError("No low approach samples")
    return float(1000*best)


def error(a, b):
    return abs((a-b+90.) % 180. - 90.)


def plan(model, q0, front, calibration, initial_red_deg):
    """Return pose, commands, planner metadata, diagnostics. Require meta['ok']."""
    pose = yaw.from_image(front, calibration, visible=False)
    red, green = pose["red"], pose["green"]
    info = dict(contour=False, narrow=False, ridge_shift_mm=0.)
    if red is not None and error(red["yaw_deg"], initial_red_deg) > 15:
        alt = yaw.from_image(front, calibration, visible=True)["red"]
        if (alt is not None and alt["excluded_interface"] > 0
                and error(alt["yaw_deg"],red["yaw_deg"]) > 15
                and error(alt["yaw_deg"],initial_red_deg) <= 15):
            info.update(contour=True, original_red_deg=red["yaw_deg"])
            red = pose["red"] = alt
    cmd, meta = yaw.make_plan(planner.plan, model, q0, pose)
    if cmd is None or not meta["ok"]:
        return pose,cmd,meta,info
    gr, gg = meta["selected_yaw_deg"]
    gap = margin(cmd,green,gr,False)
    info.update(open_gap_mm=gap)
    if gap >= PAD*1000:
        return pose,cmd,meta,info
    dr, dg = push._axes(gr)[0,:2], push._axes(gg)[0,:2]
    sign = -np.sign((np.array(green["xy_m"])-red["xy_m"]) @ dr)
    # Offset the grasp along the roof ridge and rotate the same material
    # offset into the place frame. Leave the original wrist branch intact.
    for distance in (0.,4.,8.,12.):
        shift = float(sign*distance)
        candidate, check = cmd.copy(), meta
        if distance:
            candidate, check = planner.plan(model,q0,red["xy_m"]+shift*.001*dr,
                    green["xy_m"]+shift*.001*dg,red["yaw_deg"],green["yaw_deg"])
            if not check["ok"] or check["selected_yaw_deg"] != [gr,gg]:
                continue
        new_gap = margin(candidate,green,gr,True)
        if new_gap < PAD*1000:
            continue
        candidate[BEGIN:BEGIN+PRE,7] = -1.
        candidate[BEGIN+PRE:CLOSE:2,7] = 1.
        candidate[BEGIN+PRE+1:CLOSE:2,7] = -1.
        info.update(narrow=True, ridge_shift_mm=shift, nominal_gap_mm=new_gap)
        return pose,candidate,check,info
    return pose,None,dict(meta,ok=False,violations=["approach_bridge_gap"]),info
