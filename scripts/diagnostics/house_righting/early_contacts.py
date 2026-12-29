"""Supplementary force windows for an audited E trajectory. Post-processing only.

Pair this with strict_contacts.classify(row, trace), never with an online
controller. The caller must already have verified the scene, source, sensor
mapping and v4 plan (audit.batch). No changes to any score or hazard flag.

Rows are zero-based in house_yaw_commands.py. A follow-up row j is observed
after total step 440+j+1. These are command phases, not an inferred grasp,
slip, damage, or proof of clearance. Count each physical tick at most once
per window. Forces are measured normal resultants, without friction.
"""
import numpy as np

# Frozen v4 and E clocks, not fitted to particular cases.
PREFIX, CAP = 440, 1200                  # house_righting.rollout
NROWS, CLOSE, RELEASE = 775, 215, 640   # house_yaw_commands.plan
PICKUP_END = 222                         # release_guard.LAST, completed step
TURN_BEGIN, TURN_END = 315, 495          # house_yaw_commands, inclusive rows
MAX_DELAY = 6                            # release_guard.MAX_DELAY
ORDER = ("roof_on_bridge_z_N", "bridge_on_table_z_N", "roof_on_table_z_N",
         "left_roof_N", "right_roof_N", "fingers_bridge_N", "rear_wall_N")


def audit(row, trace):
    """Return flat columns, absolute completed steps and newtons.

    preclose uses the fixed model close (step 656) even when pre-shaping
    pulses are sent. before_sustained uses the start of the final uninterrupted
    close through v4 step 640. Report both to distinguish the two clocks.
    lift follows the pickup observation and precedes the turn rows. turn
    covers the nominal transfer turn including its two endpoints.

    A window with no executed samples has None in every field. For partial
    windows, samples reports the observed denominator only. first is None
    if there was no positive force. No v4 means no v4 observations.
    """
    n = row["steps"]
    if (type(n) is not int or not PREFIX <= n <= CAP or row["executed_followup"] is not (n > PREFIX)
            or not np.array_equal(trace["step"], np.arange(n+1))
            or not np.array_equal(trace["step_dt_s"], 1/60)
            or not np.array_equal(trace["contact_order"], ORDER)):
        raise ValueError("Incorrect E clock, execution flag or contact order")

    def array(key, shape):
        a = np.asarray(trace[key])
        if a.shape != shape or a.dtype.kind not in "fiu" or not np.isfinite(a).all():
            raise ValueError("Bad "+key)
        return a

    action = array("action", (n, 8))
    plan = array("followup", (NROWS if n > PREFIX else 0, 8))
    forces = array("contacts", (n+1, 7))
    bridge = array("roof_bridge_norm_N", (n+1,))
    if ((forces[:, 3:5] < 0).any() or (bridge < 0).any()
            or (abs(forces[:, 0]) > bridge + 1e-5).any()):
        raise ValueError("Inconsistent normal force")

    # A planned run of -1 may begin a few ticks before nominal step 656.
    # Only count executed observations, never an unobserved future command.
    start = None
    if n > PREFIX:
        grip = plan[:, 7]
        if (not np.array_equal(action[PREFIX:], plan[:n-PREFIX])
                or not np.isin(grip, (-1, 1)).all() or grip[0] != 1
                or not (grip[CLOSE:RELEASE] == -1).all()
                or not (grip[RELEASE+MAX_DELAY:] == 1).all()
                or (np.diff(grip[RELEASE-1:]) < 0).any()):
            raise ValueError("Unexpected v4 commands")
        start = PREFIX + int(np.flatnonzero(grip[:CLOSE] == 1)[-1]) + 2

    result = dict(v4_sustained_close_first=start if start is not None and start <= n else None)

    def record(key, values, lo, hi):
        samples = values[lo:min(hi, n)+1]
        hits = np.flatnonzero(samples > 0.)
        result[key+"_samples"] = len(samples) or None
        result[key+"_ticks"] = len(hits) if len(samples) else None
        result[key+"_first"] = lo+int(hits[0]) if len(hits) else None
        result[key+"_N"] = float(samples.max()) if len(samples) else None

    # Larger of the two finger magnitudes. A bilateral hit is one tick.
    tips = forces[:, 3:5].max(axis=1)
    record("v4_preclose_roof", tips, PREFIX+1, PREFIX+CLOSE)                    # 441..655
    record("v4_before_sustained_roof", tips, PREFIX+1, start-1 if start else PREFIX)
    # Use the full force norm. A lateral brush or downward reaction can
    # have zero or negative Fz, unlike expected upward support at placement.
    record("v4_lift_bridge", bridge, PREFIX+PICKUP_END+1, PREFIX+TURN_BEGIN)     # 663..755
    record("v4_turn_bridge", bridge, PREFIX+TURN_BEGIN+1, PREFIX+TURN_END+1)    # 756..936
    return result
