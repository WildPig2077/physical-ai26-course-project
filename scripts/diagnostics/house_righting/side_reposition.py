"""Two-gate development fallback for a roof whose forward sweep is obstructed.

First push the long flat side away from the bridge. Look again from a raised
hand, then re-run both the swept-box and tool checks on the new RGB estimate.
This is a bounded contact manipulation, never a reset or a replacement pose.
"""
from __future__ import annotations

import numpy as np

from scripts.diagnostics.house_xy_yaw_vision import projection
from scripts.diagnostics.house_righting import gate_lead as trim, side_plan

up = side_plan.up
p = up.p

SLIDE = .050
PRE_TILT_DEG = 9.
RECHECK = 252
TRANSFER = 40
DESCENT = TRANSFER + 30
WAIT = up.GATE_END-174
FIELDS = ("red_xy", "red_yaw_deg", "roll_deg", "green_xy", "green_yaw_deg")


def _box_separation(center, axes, half, other, rotation, width):
    a = up._clearance(center + (up._BOX*half) @ axes, other, rotation, width)
    b = up._clearance(other + (up._BOX*width) @ rotation, center, axes, half)
    return float(1e3*max(a, b))


def _first_safety(q0, paths, pose, d, active):
    red = pose["red_xy"]
    green = pose["green_xy"]
    gy = pose["green_yaw_deg"]
    stats = side_plan._check(q0, paths, red, d, green, gy)
    axes = np.array([[d[1], -d[0], 0.], d, [0., 0., 1.]])
    other = np.r_[green, p.TABLE+.019277]
    rotation = up._axes(gy)
    width = np.array([.032129, .019278, .019277])
    # The entire translated side-resting box plus another 10 mm either way.
    center = np.r_[red, p.TABLE+.017695] + .5*SLIDE*d
    half = np.array([.035356, .017678+.5*SLIDE+.010, .017695])
    slide = _box_separation(center, axes, half, other, rotation, width)
    # Also screen a tumble in the direction of this first push, anywhere
    # along the nominal slide. Never use this in place of the forward check.
    tumble = _box_separation(np.r_[red, p.TABLE+.02502]+(.022695+.5*SLIDE)*d,
                            axes, np.array([.035356, .040374+.5*SLIDE, .02502]),
                            other, rotation, width)
    q = np.vstack([paths["push"], paths["exit"]])
    _, hulls = up._hulls(np.column_stack((q, np.full((len(q), 2), p.OPEN))))
    passive = 1e3*min(up._clearance(hulls[i], center, axes, half) for i in
                      (int(active == "left"), 2))
    if not min(slide, tumble, passive) >= 5.:
        raise ValueError("Repositioning sweep or passive hand clearance")
    return dict(stats, slide_bridge_mm=slide, reverse_tumble_bridge_mm=tumble,
                passive_roof_mm=float(passive))


def _translate(q, delta, steps):
    pos, R = p.arm.forward(q[None, :])
    goals = pos + p.ease(steps)*(delta @ up._BASE)
    return side_plan._solve(np.tile(q, (steps, 1)), goals, np.tile(R, (steps, 1, 1)))[0]


def compensate(qgate, chain):
    # Counter the measured coupled J1/J3 displacement lag on this long sweep.
    # Rounded arm-only response from free motion; no object motion is sampled.
    chain = chain.copy()
    joints = [0, 2, 4, 6]
    mass = np.array([[1.20, 1.02, -.03, 0.], [1.02, 1.10, .01, 0.],
                     [-.03, .01, .06, 0.], [0., 0., 0., .004]])
    velocity = np.diff(np.vstack((qgate, chain)), axis=0)[:, joints]*60
    dv = np.diff(velocity, axis=0, prepend=np.zeros((1, 4)))
    chain[:-1, joints] += (.05*velocity + dv@mass.T)[:-1]
    return chain


def _rho_mm(pose, camera):
    """Scale each contour residual at its fitted centre. This is a heuristic, not a bound."""
    if camera is None:
        raise ValueError("Missing fixed front calibration")
    P = projection(camera["pos_m"], camera["quat_wxyz"], camera["intrinsics"])
    rho = 0.
    for colour, height, error in (("red", .017695, pose["red_edge_error_px"]),
                                  ("green", .019277, pose["green"]["edge_error_px"])):
        h = P @ np.r_[pose[colour+"_xy"], p.TABLE+height, 1.]
        if not np.isfinite(h).all() or h[2] <= 0 or not 0. <= error <= 1.5:
            raise ValueError("Invalid initial contour or depth")
        jacobian = (P[:2, :2] - h[:2, None] * P[2:, :2] / h[2]) / h[2]
        scale = np.linalg.svd(jacobian, compute_uv=False)[-1]
        if not np.isfinite(scale) or scale <= 0:
            raise ValueError("Invalid local image scale")
        rho += 1000 * error / scale
    if not np.isfinite(rho):
        raise ValueError("Invalid visual scale")
    return float(rho)


def pixel_margin(pose, plan, camera):
    if (camera is None or not pose.get("ok") or pose.get("reason") != "side"
            or plan.get("ok") is not True or plan.get("violations") != []
            or plan.get("tilt_deg") not in (12., 14., 16.)
            or plan.get("original_violations") != ["tool_bridge"]
            or not plan["roof_bridge_mm"] >= 5.):
        return None
    rho = _rho_mm(pose, camera)
    remaining = plan["roof_bridge_mm"] - rho
    if not np.isfinite(remaining):
        raise ValueError("Invalid visual margin")
    return dict(version=2, rho_mm=rho, remaining_margin_mm=float(remaining), below_pad=bool(remaining < 5.))


def first(q0, pose, rejection, *, camera=None):
    margin = pixel_margin(pose, rejection, camera)
    if not eligible(pose, rejection) and not (margin and margin["below_pad"]):
        raise ValueError("Repositioning requires a swept-roof rejection or insufficient visual margin")
    home = np.asarray(q0[:7], float)
    red = np.array(pose["red_xy"])
    d = np.r_[rejection["ridge_dir_xy"], 0.]
    yaw = rejection["hand_yaw_deg"]
    start = np.r_[red, p.TABLE+p.TOOL+p.HEIGHT]+(p.OPEN-p.RIDGE-p.GAP)*d
    refs = up._segment(home, start, start+(p.GAP+SLIDE-.009)*d, yaw, -d)
    # The old flat spare finger intersects the full swept envelope for
    # long strokes. Lift it over the entire box; keep every clearance test.
    refs, shift, dy, err = side_plan._tilt(refs, -d, PRE_TILT_DEG)
    qgate = refs["approach"][-1]
    push = _translate(qgate, (p.GAP+SLIDE)*d, 36)
    lift = _translate(push[-1], -.010*d+[0., 0., .043], 24)
    chain = compensate(qgate, np.vstack((push, lift)))
    push, lift = chain[:36], chain[36:]
    paths = dict(approach=refs["approach"], push=push, exit=lift, cancel=refs["cancel"])
    active = "left" if rejection["active"]=="right" else "right"
    stats = _first_safety(q0, paths, pose, d, active)
    stats["cancel_roof_mm"] = _withdraw(paths, pose)
    if margin is not None:
        stats["pixel_margin"] = margin
    elif camera is not None:
        # A rejected roof sweep also needs the second-view guard when enabled.
        stats["check_second_margin"] = True
    return paths, dict(ok=True, violations=[], stage="slide", active=active, hand_yaw_deg=yaw,
                       ridge_dir_xy=(-d[:2]).tolist(), push_dir_xy=d[:2].tolist(),
                       palm_start_m=(start+shift).tolist(), palm_end_m=(start+shift+(p.GAP+SLIDE)*d).tolist(),
                       face_shift_mm=1000*float(dy), pre_tilt_deg=PRE_TILT_DEG, nominal_slide_mm=1000*SLIDE,
                       red_origin_m=red.tolist(), ik_error_um=1e6*err,
                       **stats)


def _guard_spare_finger(q0, pose, refs, plan, camera):
    """Choose the smallest whole-degree wrist tilt restoring the second-view reserve."""
    rho = _rho_mm(pose, camera)
    gap = plan["tool_bridge_mm"]
    if gap-rho < 5.:
        if "tilt_deg" in plan:
            raise ValueError("Insufficient margin on a tilted second push")
        # Rebuild the unraised reference. _candidate applies +3 mm exactly once.
        flat, base = up.path(q0, **{key: pose[key] for key in FIELDS})
        if not base["ok"] or base["violations"]:
            raise ValueError("Unsafe flat reference for the second push")
        base["push_raise_mm"] = plan["push_raise_mm"]
        for deg in range(1, int(PRE_TILT_DEG)+1):
            try:
                refs, plan = side_plan._candidate(q0, flat, base, pose["red_xy"], pose["green_xy"],
                                                  pose["green_yaw_deg"], float(deg))
            except ValueError:
                continue
            if plan["tool_bridge_mm"]-rho >= 5.:
                break
        else:
            raise ValueError("No second push with spare finger clearance")
    return refs, dict(plan, second_margin=dict(rho_mm=rho, original_tool_bridge_mm=gap,
                                               remaining_margin_mm=plan["tool_bridge_mm"]-rho))


def second(q0, pose, previous, hover, *, camera=None):
    if not pose["ok"] or pose["reason"] != "side":
        raise ValueError("No new clear front estimate of a side-resting roof")
    d = np.r_[previous["push_dir_xy"], 0.]
    delta = np.asarray(pose["red_xy"])-previous["red_origin_m"]
    motion = np.array([[d[1], -d[0]], d[:2]]) @ delta
    if abs(motion[0]) > .010 or not 0. < motion[1] <= SLIDE+.010:
        raise ValueError("Measured image displacement outside the screened slide")
    kwargs = {key: pose[key] for key in FIELDS}
    refs, plan = side_plan.path(q0, **kwargs, raise_mm=3)
    if not plan["ok"] or not plan["roof_bridge_mm"] >= 5.:
        raise ValueError("Second swept-roof or tool rejection")
    if np.dot(plan["ridge_dir_xy"], d[:2]) < np.cos(np.deg2rad(10.)):
        raise ValueError("Unexpected change in image orientation")
    if "pixel_margin" in previous or previous.get("check_second_margin"):
        refs, plan = _guard_spare_finger(q0, pose, refs, plan, camera)
    # Use the already validated entry pose at the original gate. This time the
    # arm starts from the post-slide hover, with a validated reverse exit.
    # Use the same 2:1, 30-tick shaper as the original approach to reduce
    # measured J1/J3 lag. Both gate windows retain their 18-tick bound.
    approach = up._shape(hover + p.ease(TRANSFER)*(refs["approach"][-1]-hover), hover)
    approach = compensate(hover, approach)
    cancel = np.vstack((approach[-2::-1], hover))
    # Pad only the static CPU check to its expected 174 pre-gate samples.
    check = dict(refs, approach=np.vstack((np.tile(hover, (174-DESCENT, 1)), approach)),
                 cancel=cancel)
    stats = side_plan._check(hover, check, pose["red_xy"], np.r_[plan["ridge_dir_xy"], 0.],
                             pose["green_xy"], pose["green_yaw_deg"])
    if "second_margin" in plan and stats["tool_bridge_mm"]-plan["second_margin"]["rho_mm"] < 5.:
        raise ValueError("Insufficient connector finger clearance")
    stats["cancel_roof_mm"] = _withdraw(check, pose)
    milestones = np.vstack((approach[-1], refs["push"][-1]))
    z = side_plan.geometry(np.column_stack((milestones, np.full((2, 2), p.OPEN))), plan)[:, 0]
    if not np.allclose(z, [29., 32.], atol=.01, rtol=0):
        raise ValueError("Unexpected gate or push height")
    return dict(refs, approach=approach, cancel=cancel), dict(plan, connector=stats,
                shift_xy_local_mm=(1e3*motion).tolist(), stage="righting")


def eligible(pose, rejection):
    """No family, case index, object telemetry or success label enters this decision."""
    violations = set(rejection.get("violations", ()))
    return bool(pose.get("ok") and pose.get("reason") == "side" and not rejection["ok"]
                and "roof_bridge" in violations and violations <= {"tool_bridge", "roof_bridge"}
                and rejection["roof_bridge_mm"] < 5.)


def prepare(q0, pose, rejection, *, camera=None):
    """Leave the original plan intact if no slide is warranted or its preflight fails."""
    if eligible(pose, rejection) or camera is not None:
        try:
            return first(q0, pose, rejection, camera=camera)
        except (ValueError, np.linalg.LinAlgError):
            return None
    return None


def _withdraw(paths, pose):
    # Test the reverse path separately against the side-resting roof.
    arm = paths["cancel"]
    _, hulls = up._hulls(np.column_stack((arm, np.full((len(arm), 2), p.OPEN))))
    center = np.r_[pose["red_xy"], p.TABLE+.017695]
    axes = up._axes(pose["red_yaw_deg"])
    clearance = 1e3*min(up._clearance(h, center, axes, np.array([.035356, .017678, .017695]))
                        for h in hulls)
    if not clearance >= 5.:
        raise ValueError("Insufficient roof clearance on gate cancellation")
    return float(clearance)


def contact_alert(forces, fingertips, allowed):
    """Normalized robot-only link forces and original hand/wall channels."""
    f = np.asarray(forces)
    left, right, bridge, wall = fingertips
    if f.shape != (11, 17) or not np.isfinite(f).all() or not np.isfinite(fingertips).all():
        raise ValueError("Incomplete robot forces")
    roof = f[:, 2].copy()
    if allowed == "left":
        roof[9] = left = 0.
    elif allowed == "right":
        roof[10] = right = 0.
    return [float(max(wall, f[:, 3:6].max())), float(f[:, 0].max()),
            float(max(roof.max(), left, right, bridge, f[:, 1].max(), f[:, 6:].max()))]


def run(q0, pose, rejection, prepared, controller, observe, issue, recheck, *, camera=None):
    """Run exactly 440 calls to issue(cmd8). Call recheck() only at elevated step 252.

    observe(completed_steps) supplies q9, qd9, normalized robot force magnitudes
    and [left_roof, right_roof, fingers_bridge, rear_wall]. No object poses.
    """
    paths, active = prepared
    info = dict(version=1, original=rejection, first=active, started=False, trim={}, status="approach")
    row = dict(reposition=info, gate={}, gate_trim={}, push_started=False, alarms=[],
               plan=dict(ok=False, violations=["slide_gate"]))
    refs, commands = [], []
    heights = [side_plan.geometry(q0, active)[0]]
    q, qd, forces, fingers = observe(0)
    initial = contact_alert(forces, fingers, None)
    if max(initial) > 0:
        row["alarms"].append([0, *initial])
    stopped = None

    def advance(ref, allowed=None, correction=None, tick=None):
        nonlocal q, qd, stopped
        now = len(refs)
        prior = commands[-1][:7] if now else np.asarray(q0[:7])
        if not row["alarms"]:
            try:
                cmd = controller.update(ref, q, qd)
                if correction:
                    cmd = trim.adjust(cmd, correction, tick)
                if not np.all(abs(cmd[:7].astype(float)-prior)*60 <= p.LIMIT):
                    raise ValueError("Command rate")
            except ValueError:
                info["guard_step"] = now+1
                row["alarms"].append([now+1, 0., 0., 0.])
        if row["alarms"]:
            # Never attempt a blind retreat after unexpected physical contact.
            # Brake toward the measured joints within the original rate limit.
            if stopped is None:
                delta = np.clip(q[:7]-prior, -.995*p.LIMIT/60, .995*p.LIMIT/60)
                stopped = np.r_[np.clip(prior+delta, p.arm._LOW+1e-5, p.arm._HIGH-1e-5), 1.].astype(np.float32)
            cmd, ref = stopped, stopped[:7]
        issue(cmd)
        refs.append(np.asarray(ref))
        commands.append(cmd)
        q, qd, forces, fingers = observe(now+1)
        heights.append(side_plan.geometry(q, active)[0])
        alert = contact_alert(forces, fingers, allowed)
        if max(alert) > 0:
            row["alarms"].append([now+1, *alert])

    def gate(estimate, refs_in, record, key):
        for ref in refs_in["approach"]:
            advance(ref)
        begin = len(refs)
        last = refs_in["approach"][-1]
        if not up.gate(heights) and not row["alarms"]:
            record[key] = trim.pulse(q, last, estimate, qd=qd)
        while len(refs) < begin+WAIT and not row["alarms"] and not up.gate(heights):
            advance(last, correction=record[key], tick=trim.START+len(refs)-begin)
        ok = up.gate(heights) and not row["alarms"]
        record["gate"] = dict(step=len(refs), last_four_mm=heights[-4:],
                              alarm=row["alarms"].copy(), passed=ok)
        return ok

    def move(sequence, allowed=None):
        for ref in sequence:
            advance(ref, allowed)

    if not gate(pose, paths, info, "trim"):
        move(paths["cancel"])
        info["status"] = "first_gate_cancel"
    else:
        info["started"] = True
        move(np.vstack((paths["push"], paths["exit"])), active["active"])
        while len(refs) < RECHECK:
            advance(paths["exit"][-1])
        if not row["alarms"]:
            updated = info["estimate"] = recheck()
            try:
                following, plan = second(q0, updated, active, paths["exit"][-1], camera=camera)
            except ValueError as exc:
                # The first action is already withdrawn to its checked hover.
                info["status"] = "hover_after_refusal"
                row["plan"] = dict(ok=False, violations=["second_rejected"], error=str(exc))
            else:
                active = row["plan"] = plan
                if gate(updated, following, row, "gate_trim"):
                    row["push_started"] = True
                    move(following["push"], active["active"])
                    move(following["exit"][:440-len(refs)], active["active"])
                    info["status"] = "second_push"
                else:
                    move(following["cancel"])
                    info["status"] = "second_gate_cancel"
    while len(refs) < 440:
        advance(refs[-1])
    if row["alarms"]:
        info["status"] = "stopped"
    return row, np.asarray(refs), np.asarray(heights)
