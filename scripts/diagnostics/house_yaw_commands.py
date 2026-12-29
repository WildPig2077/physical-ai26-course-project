"""Offline v4 XY + analytic yaw pilot. Import from the reviewed checkout.

Inputs are measured or estimated upright geometric centers, not USD roots.
Checks concern targets only. Contacts, motion tracking and support need simulation.
Rows are zero-based at 60 Hz. No simulation data or model is loaded here.
"""
import numpy as np

from scripts.advanced import house_visual_il as arm
from scripts.diagnostics.house_xy_yaw_ik import equivalent

# In the prior v4 cloud development runs the held roof cleared the bridge
# by at least 50 mm throughout steps 315..495. This is NOT a live clearance.
TURN_BEGIN, TURN_END = 315, 495
RATES = np.array([2.175]*4 + [2.61]*3)  # Franka URDF reference, rad/s
DT = 1/60


def _ease(t):
    return t**3*(10 - 15*t + 6*t**2)


def _reference(model, q0, xy, *, ridge_drop_mm=0.):
    """Reviewed v4 decoder with base-frame XY anchors replacing the pixel map."""
    # World to base at (3.3, .35, .28), +90 degrees. Gains expect green, red.
    anchors = np.column_stack([xy[:, 1]-.35, 3.3-xy[:, 0]])[::-1]
    target = model["mean_p"].copy()
    target[:, :2] += model["gains"] @ (anchors-model["xy0"])
    n = int(model["startup_end"])
    close = int(model["events"][0])
    q = model["reference"].copy()
    q[n:] = arm.decode(q[n:], target[n:], model["mean_R"][n:])
    q[:n] = q0[:7] + _ease(np.arange(1, n+1)/(n+1))[:, None]*(q[n]-q0[:7])
    sigma = int(model["sigma"])
    original = arm._smooth_commands(q, model["events"], sigma)
    phase = _ease(np.linspace(0., 1., close-n+1)[1:-1])
    target[n+1:close, 2] = target[n, 2] + phase*(target[close, 2]-target[n, 2])
    q[n+1:close] = arm.decode(model["reference"][n+1:close], target[n+1:close], model["mean_R"][n+1:close])
    q = arm._smooth_commands(q, model["events"], sigma)
    q[close:] = original[close:]
    p, R = arm.forward(q[n+1:-1])
    height = arm.height_offset(model)[n+1:-1]
    if ridge_drop_mm:
        # Preserve the trained weights and quintic ramp. Only this candidate's
        # Cartesian targets change, before normal IK and full command checks.
        height = height * (1. - .001*ridge_drop_mm/float(model["grasp_raise_m"]))
    p[:, 2] += height
    q[n+1:-1] = arm.decode(q[n+1:-1], p, R)
    return q


def _branch(q, q0, angles, model):
    # Preserve the paired turn. A common half turn swaps both wrist branches
    # without changing the transfer. Keep nominal orientation when feasible.
    pair = equivalent(q[model["events"]], (angles+90) % 180-90)
    rows = np.arange(len(q))
    approach = _ease(np.minimum((rows+1)/(int(model["startup_end"])+1), 1.))
    carry = _ease(np.clip((rows-TURN_BEGIN)/(TURN_END-TURN_BEGIN), 0., 1.))
    choices = []
    for shift in (0., -180., 180., -360., 360.):
        a, b = pair+shift
        yaw = a*approach+(b-a)*carry
        wrist = q[:, 6]-np.radians(yaw)  # Downward local Z reverses the yaw sign.
        margin = min(wrist.min()-arm._LOW[6], arm._HIGH[6]-wrist.max())
        peak = np.max(np.abs(np.diff(np.r_[q0[6], wrist])))/DT
        rank = (margin < 0 or peak > RATES[6], abs(a), -margin)
        choices.append((rank, yaw, wrist))
    _, yaw, wrist = min(choices, key=lambda item: item[0])
    q[:, 6] = wrist
    return yaw


def _geometry(q):
    hand, R = arm.forward(q)
    tcp = hand + .1034*R[:, :, 2]
    world = np.column_stack([3.3-tcp[:, 1], .35+tcp[:, 0], .28+tcp[:, 2]])
    x = (R[:, :, 0]-R[:, :, 1])/np.sqrt(2)
    yaw = np.degrees(np.arctan2(x[:, 0], -x[:, 1]))
    # Open-finger frame origins, not collision tips. Height above z=.364 m.
    y_z = (R[:, 2, 0]+R[:, 2, 1])/np.sqrt(2)
    finger = (.28+hand[:, 2]+.1044*R[:, 2, 2]-.364)[:, None]+y_z[:, None]*[.04, -.04]
    return world, yaw, R, finger


def plan(model, q0, red_xy, green_xy, red_yaw_deg, green_yaw_deg, *, ridge_drop_mm=0.):
    """Return (775x8 float32 targets, JSON diagnostics). Execute only if meta['ok']."""
    xy = np.array([red_xy, green_xy], dtype=float)
    angles = np.array([red_yaw_deg, green_yaw_deg], dtype=float)
    q0 = np.asarray(q0, dtype=float)
    if (arm.model_version(model) != 4 or len(model["grip"]) != 775
            or not np.array_equal(model["events"], [215, 640])):
        raise ValueError("Expected the reviewed 775-row VisualIL v4 model")
    if (xy.shape != (2, 2) or angles.shape != (2,) or q0.shape != (9,)
            or not all(np.isfinite(a).all() for a in (q0, xy, angles))):
        raise ValueError("Expected finite q0[9], two XY centers and two yaw angles")
    if type(ridge_drop_mm) is not float or ridge_drop_mm not in (0., .5, 1., 1.5, 2.5, 3., 3.5, 4.5, 5., 5.5):
        raise ValueError("Unknown ridge descent")
    q = _reference(model, q0, xy, ridge_drop_mm=ridge_drop_mm)
    yaw = _branch(q, q0, angles, model)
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
