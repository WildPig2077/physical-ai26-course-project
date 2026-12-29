"""Retry only rejected upright plans with other half-turn wrist pairs.

The original launcher and planner stay unchanged. Decisions use only v4,
initial robot joints and the supplied pose. They never use trial outcomes.
"""
from itertools import product

import numpy as np

from scripts.diagnostics import house_yaw_commands as original
from scripts.diagnostics.house_yaw_commands import DT, RATES, TURN_BEGIN, TURN_END, _geometry, arm


def _validate(model, q0, xy, angles, q, yaw):
    # Verbatim float32 checks from house_yaw_commands.plan. A test guards drift.
    cmd = np.column_stack([q, model["grip"]]).astype(np.float32)
    if not np.isfinite(cmd).all():
        raise ValueError("Non-finite decoded trajectory")
    # Validate the exact float32 commands including the first step from q0.
    q = cmd[:, :7].astype(float)
    n = int(model["startup_end"])
    events = model["events"]
    tcp, actual, R, finger = _geometry(q)
    xy_error = np.linalg.norm(tcp[events, :2]-xy, axis=1)*1000
    angle_error = np.abs((actual[n:]-yaw[n:]+180) % 360-180)
    event_error = np.abs((actual[events]-angles+90) % 180-90)
    path = np.vstack([q0[:7], q])
    margin = np.minimum(path-arm._LOW, arm._HIGH-path).min()
    speed = np.abs(np.diff(path, axis=0)).max(axis=0)/DT
    # Ideal rigid, horizontal roof lifted from the table, ignoring contact slip.
    clearance = tcp[TURN_BEGIN:TURN_END+1, 2].min()-tcp[215, 2]-.038554
    tilt = np.degrees(np.arccos(np.clip(-R[n:, 2, 2], -1, 1)))
    violations = []
    if margin <= 1e-6:
        violations.append("joint_limit_or_saturation")
    if (speed > RATES).any():
        violations.append("joint_target_rate")
    if xy_error.max() > .1:
        violations.append("endpoint_xy")
    if max(angle_error.max(), event_error.max(), tilt.max()) > .1:
        violations.append("hand_orientation")
    if clearance <= 0:
        violations.append("nominal_turn_clearance")
    return cmd, dict(ok=not violations, violations=violations,
                     selected_yaw_deg=yaw[events].tolist(), turn_deg=float(yaw[640]-yaw[215]),
                     turn_rows=[TURN_BEGIN, TURN_END], j7_deg=np.degrees(q[events, 6]).tolist(),
                     min_margin_deg=float(np.degrees(margin)), peak_rad_s=speed.tolist(),
                     max_step_rad=float(speed.max()*DT), tcp_at_events_m=tcp[events].tolist(),
                     xy_error_mm=xy_error.tolist(), max_yaw_error_deg=float(angle_error.max()),
                     max_tilt_deg=float(tilt.max()), min_open_finger_frame_mm=(1000*finger[:215].min(0)).tolist(),
                     nominal_turn_clearance_mm=float(1000*clearance))


def _alternatives(model, q0, xy, angles, initial_pair):
    q = original._reference(model, q0, xy)
    rows = np.arange(len(q))
    approach = original._ease(np.minimum((rows+1)/(int(model["startup_end"])+1), 1.))
    carry = original._ease(np.clip((rows-TURN_BEGIN)/(TURN_END-TURN_BEGIN), 0., 1.))
    for offsets in product(range(-2, 3), repeat=2):
        pair = (angles+90) % 180-90 + 180*np.array(offsets)
        if np.allclose(pair, initial_pair, rtol=0, atol=1e-9):
            continue
        a, b = pair
        yaw = a*approach+(b-a)*carry
        trial = q.copy()
        trial[:, 6] -= np.radians(yaw)
        yield _validate(model, q0, xy, angles, trial, yaw)


def plan(model, q0, red_xy, green_xy, red_yaw_deg, green_yaw_deg):
    command, meta = original.plan(model, q0, red_xy, green_xy, red_yaw_deg, green_yaw_deg)
    if meta["ok"] and not meta["violations"]:
        return command, meta
    xy = np.asarray([red_xy, green_xy], float)
    angles = np.asarray([red_yaw_deg, green_yaw_deg], float)
    valid = []
    tested = 0
    for cmd, info in _alternatives(model, np.asarray(q0, float), xy, angles, meta["selected_yaw_deg"]):
        tested += 1
        if info["ok"] and not info["violations"]:
            rank = (abs(info["turn_deg"]), abs(info["selected_yaw_deg"][0]), -info["min_margin_deg"])
            valid.append((rank, cmd, info))
    if valid:
        _, command, chosen = min(valid, key=lambda item: item[0])
    else:
        chosen = meta
    return command, dict(chosen, fallback=dict(original=meta, tested=tested, feasible=len(valid)))
