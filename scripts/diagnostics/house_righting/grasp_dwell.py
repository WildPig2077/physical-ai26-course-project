"""Pre-grasp alternatives for v4 under a binary gripper command.

Positive and negative gripper commands retain their original binary meaning.
The width envelope assumes free travel at 0.2 m/s per finger. It tests only
nominal separation. Measured aperture and contacts remain necessary.
"""
import numpy as np

from scripts.diagnostics.house_righting import grasp_guard as base


def reference(row):
    """Use the latest successful image of the resting roof before righting."""
    if row.get("reposition",{}).get("started"):
        pose = row["reposition"]["estimate"]
        if not pose["ok"] or pose["reason"] != "side":
            raise ValueError("Missing fresh side estimate")
    else:
        pose = row["input"]
    angle = float(pose["red_yaw_deg"])
    if not np.isfinite(angle):
        raise ValueError("Invalid reference direction")
    return angle


def gap(cmd, green, heading):
    """Same clipped convex volumes as the guard, with time-varying opening."""
    # Prior to the first close the fingers are at the open mechanical stop.
    u = cmd[:base.CLOSE, 7]
    depth = np.maximum.accumulate(np.r_[0., u.cumsum()])[1:]-u.cumsum()
    if np.max(depth) > base.PRE or depth[-1] != base.PRE:
        raise ValueError("Unexpected closing depth")
    width = base.push.p.OPEN - depth*(.2/60)
    _, parts = base.push._hulls(np.column_stack((cmd[:base.CLOSE,:7], width, width)))
    axes = base.push._axes(green["yaw_deg"])
    test = np.vstack((axes[:2],base.push._axes(heading)[:2]))
    half = np.array([.032129,.019278,.019277]) @ abs(axes @ test.T)
    box = np.r_[green["xy_m"],base.push.p.TABLE+.019277]
    best = np.inf
    for part in parts:
        z = part[:,:,2] - (box[2]+.019277+base.PAD)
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


def _original(model, q0, front, calibration, initial_red_deg):
    pose, cmd, meta, info = base.plan(model, q0, front, calibration, initial_red_deg)
    if cmd is None or not info["narrow"]:
        return pose,cmd,meta,info
    for begin, dwell in ((183,2), (181,2), (183,1)):
        trial = cmd.copy()
        trial[:begin,7] = 1.
        trial[begin:begin+base.PRE,7] = -1.
        k = begin+base.PRE
        while k < base.CLOSE:
            n = min(dwell, (base.CLOSE-k)//2)
            if n < 1:
                raise ValueError("Incomplete pre-grasp cycle")
            trial[k:k+n,7] = 1.
            trial[k+n:k+2*n,7] = -1.
            k += 2*n
        clearance = gap(trial,pose["green"],meta["selected_yaw_deg"][0])
        if clearance >= 1000*base.PAD:
            info.update(nominal_gap_mm=clearance, begin=begin, dwell=dwell,
                        switches=int(np.count_nonzero(np.diff(trial[:,7]))))
            return pose,trial,meta,info
    return pose,cmd,meta,dict(info,begin=base.BEGIN,dwell=1,switches=int(np.count_nonzero(np.diff(cmd[:,7]))))

# Alternate waveform for a guarded trial. Only replace a previously accepted
# narrow command. The original binary signal is retained when a short,
# fully open ridge shift suffices. All event indices count completed ticks.
def _wave(command, begin, dwell):
    out = command.copy()
    out[:base.CLOSE, 7] = 1.
    if dwell:
        out[begin:begin+base.PRE, 7] = -1.
        ticks = base.CLOSE - begin - base.PRE
        if ticks < 0 or ticks % (2*dwell):
            raise ValueError("Incomplete pre-grasp cycle")
        out[begin+base.PRE:base.CLOSE, 7] = np.tile([1.]*dwell+[-1.]*dwell, ticks//(2*dwell))
    return out


def sweep(q0, command, pose, heading):
    """Nominal per-tick convex union in mm, including the closing approach.

    Commands 1..215 use the original travel model. For closing steps 216..222
    also include the fully closed pose and the last pre-close width. The roof
    is an obstacle only through 215. An actual contact audit is still required.
    """
    u = command[:base.CLOSE, 7]
    depth = np.maximum.accumulate(np.r_[0., u.cumsum()])[1:] - u.cumsum()
    if depth.max() > base.PRE or depth[-1] not in (0, base.PRE):
        raise ValueError("Unexpected pre-grasp depth")
    width = base.push.p.OPEN - depth*(.2/60)
    red, green = pose["red"], pose["green"]
    q1 = np.column_stack((command[:base.CLOSE,:7], width, width))
    q2 = np.column_stack((command[base.CLOSE:222,:7], np.full((7, 2), width[-1])))
    _, parts = base.push._hulls(np.vstack((q0, q1, q2, q2*np.r_[np.ones(7),0.,0.])))
    axes = base.push._axes(green["yaw_deg"])
    test = np.vstack((axes[:2],base.push._axes(heading)[:2]))
    half = np.array([.032129,.019278,.019277]) @ abs(axes @ test.T)
    table = base.push.p.TABLE
    box = np.r_[green["xy_m"], table+.019277]
    roof = np.r_[red["xy_m"], table+.017678]
    red_axes = base.push._axes(red["yaw_deg"])
    best = free = floor = np.inf
    for part in parts:
        hull = np.concatenate((part[:base.CLOSE], part[1:base.CLOSE+1]), axis=1)
        free = min(free, base.push._clearance(hull, roof, red_axes, np.array([.035356,.017695,.017678])))
        floor = min(floor, part[:,:,2].min() - table)
        # For seven closing ticks cover the full inward stroke rather than
        # assuming the fingers can move through an object after load appears.
        close = np.concatenate((part[base.CLOSE:223], part[[base.CLOSE,*range(223,230)]]), axis=1)
        for group in (hull, np.concatenate((close[:-1],close[1:]), axis=1)):
            best = min(best, _below(group,box,test,half))
    return [float(1000*x) for x in (best,free,floor)]


def _below(part, box, test, half):
    z = part[:,:,2] - (box[2]+.019277+base.PAD)
    low = z.min(1) <= 0
    if not low.any():
        return np.inf
    z = z[low]
    v = (part[low]-box) @ test.T
    below = z[:,:,None] <= 0
    weight = np.divide(z[:,:,None], z[:,:,None]-z[:,None,:],
                       out=np.zeros((len(z),z.shape[1],z.shape[1])),
                       where=below & (z[:,None,:] > 0))
    cut = v[:,:,None,:]+weight[:,:,:,None]*(v[:,None,:,:]-v[:,:,None,:])
    lo = np.where(below[:,:,:,None],cut,np.inf).min((1,2))
    hi = np.where(below[:,:,:,None],cut,-np.inf).max((1,2))
    return np.maximum(lo-half,-hi-half).max(1).min()


def validate_extra_drop(value, refine, retry_ridge=False):
    if type(retry_ridge) is not bool or (retry_ridge and not refine):
        raise ValueError("Ridge retry requires refine")
    if type(value) is not float or value not in (0., 2., 4.):
        raise ValueError("Unknown extra ridge descent")
    if value and not refine:
        raise ValueError("Extra ridge descent requires refine")
    return value


def plan(model, q0, front, calibration, initial_red_deg, *, refine=False, extra_drop_mm=0.,
         retry_ridge=False):
    """Prefer a short shift with fully open jaws, then fewer pre-close switches."""
    validate_extra_drop(extra_drop_mm, refine, retry_ridge)
    baseline = _original(model, q0, front, calibration, initial_red_deg)
    pose, cmd, meta, info = baseline
    if not refine:
        return baseline
    # A valid v4 wrist branch can fail the small approach search alone.
    # Retry that refusal with the existing swept alternatives. If none pass,
    # return the original refusal. Other planning failures remain terminal.
    gap_only = (cmd is None and meta.get("ok") is False
                and meta.get("violations") == ["approach_bridge_gap"]
                and "selected_yaw_deg" in meta and "open_gap_mm" in info
                and np.isfinite(info["open_gap_mm"]) and info["open_gap_mm"] < base.PAD*1000
                and not info["narrow"] and pose["red"] is not None and pose["green"] is not None)
    if not gap_only and (cmd is None or not info["narrow"] or not meta["ok"]):
        return baseline
    red, green = pose["red"], pose["green"]
    gr, gg = meta["selected_yaw_deg"]
    dr, dg = base.push._axes(gr)[0,:2], base.push._axes(gg)[0,:2]
    first = -np.sign((np.asarray(green["xy_m"])-red["xy_m"]) @ dr) or 1.
    cache = {}
    # In an open approach keep the grasp in the centre half of the
    # 70.71 mm ridge. The largest eligible 2 mm grid point is 16 mm.
    for opened, offsets in ((True, range(2,17,2)), (False, range(8,19,2))):
        for distance in offsets:
            for shift in (float(first*distance), float(-first*distance)):
                if shift not in cache:
                    try:
                        cache[shift] = base.planner.plan(model, q0, red["xy_m"]+.001*shift*dr,
                                green["xy_m"]+.001*shift*dg,red["yaw_deg"],green["yaw_deg"])
                    except ValueError:
                        cache[shift] = (None, {})
                candidate, check = cache[shift]
                if candidate is None or not check["ok"] or check["selected_yaw_deg"] != [gr,gg]:
                    continue
                # Dwell three or two ticks, at most 12 command transitions.
                patterns = ((215,0),) if opened else ((205,3),(199,3),(193,3),(191,2))
                for begin, dwell in patterns:
                    trial = _wave(candidate, begin, dwell)
                    bridge, roof, floor = sweep(q0, trial, pose, gr)
                    if not (bridge >= 5.5 and min(roof, floor) >= base.PAD*1000):
                        continue
                    return pose, trial, check, dict(info, narrow=not opened, ridge_shift_mm=shift,
                        begin=begin, dwell=dwell, nominal_gap_mm=bridge, roof_gap_mm=roof,
                        table_gap_mm=floor, switches=int(np.count_nonzero(np.diff(trial[:,7]))))
    # A final, open approach is allowed only after the gap-only retry failed.
    # The triangular end face has a 1:1 slope. Descend as far as the extra
    # shift beyond 18 mm, at pickup AND release, keeping the material offset.
    if gap_only and model is not None:
        # The fixed-height probe stops at the first open feasible point. An
        # optional retry can instead finish the same three-point search after
        # the actual height or closing waveform has ruled out that point.
        rejected = {}
        for distance in (18.5, 19., 19.5):
            shift = float(first*distance)
            drop = distance-18.
            try:
                trial, check = base.planner.plan(model, q0, red["xy_m"]+.001*shift*dr,
                        green["xy_m"]+.001*shift*dg, red["yaw_deg"], green["yaw_deg"],
                        ridge_drop_mm=drop)
            except (ValueError, np.linalg.LinAlgError):
                continue
            if (trial is None or not check["ok"] or check["violations"]
                    or check["selected_yaw_deg"] != [gr, gg]
                    or not np.array_equal(trial[:, 7], model["grip"])):
                continue
            bridge, roof, floor = sweep(q0, trial, pose, gr)
            if (np.isfinite([bridge, roof, floor]).all() and bridge >= 5.5
                    and min(roof, floor) >= base.PAD*1000):
                if extra_drop_mm:
                    # Keep the first valid V1 shift and its closing clock.
                    # This opt-in probe changes only the material-offset height.
                    deeper = float(drop + extra_drop_mm)
                    try:
                        trial, check = base.planner.plan(model, q0, red["xy_m"]+.001*shift*dr,
                                green["xy_m"]+.001*shift*dg, red["yaw_deg"], green["yaw_deg"],
                                ridge_drop_mm=deeper)
                    except (ValueError, np.linalg.LinAlgError):
                        if retry_ridge:
                            rejected[str(shift)] = "height_ik"
                            continue
                        return baseline
                    if (trial is None or not check["ok"] or check["violations"]
                            or check["selected_yaw_deg"] != [gr, gg]
                            or not np.array_equal(trial[:, 7], model["grip"])):
                        if retry_ridge:
                            rejected[str(shift)] = "height_plan"
                            continue
                        return baseline
                    bridge, roof, floor = sweep(q0, trial, pose, gr)
                    if (not np.isfinite([bridge, roof, floor]).all() or bridge < 5.5
                            or min(roof, floor) < base.PAD*1000):
                        if retry_ridge:
                            rejected[str(shift)] = "height_clearance"
                            continue
                        return baseline
                    drop = deeper
                # One timing-only probe on the already selected lowered grasp.
                # No open pulse after the first close. The zero-cycle waveform
                # leaves all seven arm targets and the release clock untouched.
                begin = base.CLOSE-base.PRE
                trial = _wave(trial, begin, 1)
                bridge, roof, floor = sweep(q0, trial, pose, gr)
                if (not np.isfinite([bridge, roof, floor]).all() or bridge < 5.5
                        or min(roof, floor) < base.PAD*1000):
                    if retry_ridge:
                        rejected[str(shift)] = "closing_clearance"
                        continue
                    return baseline
                return pose, trial, check, dict(info, narrow=True, ridge_shift_mm=shift,
                    ridge_drop_mm=drop, begin=begin, dwell=1, preclose_ticks=base.PRE,
                    nominal_gap_mm=bridge, roof_gap_mm=roof, table_gap_mm=floor,
                    switches=int(np.count_nonzero(np.diff(trial[:, 7]))),
                    **({"rejected_before_retry": rejected} if rejected else {}),
                    **({"extra_drop_mm": extra_drop_mm} if extra_drop_mm else {}))
        if rejected:
            return pose, cmd, meta, dict(info, rejected_before_retry=rejected)
    return baseline
