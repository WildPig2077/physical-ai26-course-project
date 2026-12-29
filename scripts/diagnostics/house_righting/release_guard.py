"""Preserve the high-drop guard. Optionally refine release after an XY brake.

All event numbers are completed 60 Hz follow-up steps. Detect the pickup
from measured total finger opening during the uninterrupted close. No
object telemetry, episode ID or contact labels are used.
"""
import numpy as np

from scripts.diagnostics import house_yaw_commands as yaw

FIRST, LAST = 215, 222
EARLY, DECIDE, RISE = 636, 640, 653
# Millimetres. Asset dimensions, then a design target, not a score tolerance.
ROOF_WIDTH_MM, BRIDGE_MM, TARGET_MM = 35.390, 38.554, 2.
# Reserve six open ticks before the original first withdrawal command.
MAX_DELAY = 6
LOOKAHEAD = DECIDE - EARLY  # never extrapolate longer than the measured interval


def _micro_delay(gap, drop):
    """Nearest physical tick to 2 mm, ties earlier. Never clip a longer delay."""
    if not 0 < drop <= TARGET_MM/2:
        return 0
    boundaries = TARGET_MM + (np.arange(LOOKAHEAD+1)+.5)*drop
    ticks = int(np.count_nonzero(gap > boundaries))
    return ticks if ticks <= LOOKAHEAD else 0


def adjust(commands, pickup, q636, q640, *, trim_applied, micro=False):
    """Return a separate plan. A prior brake excludes the six-tick correction."""
    base = np.asarray(commands)
    q = np.asarray(pickup, dtype=float)
    if (type(micro) is not bool or q.shape != (LAST-FIRST+1, 9) or not np.isfinite(q).all()
            or base.shape != (775, 8) or base.dtype != np.float32 or not np.isfinite(base).all()
            or not np.isin(base[:,7], (-1.,1.)).all() or not isinstance(trim_applied,(bool,np.bool_))
            or not (base[LAST-1:DECIDE,7] == -1).all() or not (base[DECIDE:,7] == 1).all()):
        raise ValueError("Expected a complete v4 plan and the joint history of the final close")
    closed = base[FIRST-1:LAST,7] == -1
    sustained = np.logical_and.accumulate(closed[::-1])[::-1]
    crossed = np.flatnonzero(sustained & (q[:,7:].sum(axis=1)*1000 <= ROOF_WIDTH_MM))
    # If no event was detected, record a diagnostic estimate only and veto execution.
    at = FIRST+int(crossed[0]) if len(crossed) else LAST
    measured = np.asarray([q[at-FIRST], q636, q640], dtype=float)
    if measured.shape != (3, 9) or not np.isfinite(measured).all():
        raise ValueError("Expected three finite joint samples")
    z = yaw._geometry(measured[:, :7])[0][:, 2] * 1000
    gap = float(z[2] - z[0] - BRIDGE_MM)
    drop = float((z[1] - z[2]) / (DECIDE - EARLY))
    widths = 1000 * measured[:, 7:].sum(axis=1)
    h = yaw._geometry(base[DECIDE-1:RISE, :7].astype(float))[0][:, 2]
    delay = 0
    if not len(crossed):
        reason = "no_width_event"
    elif np.any((widths < 20.) | (widths > 45.)):
        reason = "grasp_guard"
    elif (np.diff(h)[:-1] > 1e-6).any() or h[-1] <= h[-2]:
        reason = "withdrawal_guard"
    elif not 0 < drop <= TARGET_MM/2:
        reason = "descent_guard"
    elif trim_applied:
        # The measured net descent must continue in both upcoming arm targets.
        if micro and (np.diff(h)[:LOOKAHEAD] < 0).all():
            delay = _micro_delay(gap, drop)
        reason = "micro_delay" if delay else "prior_brake"
    elif gap <= TARGET_MM + (MAX_DELAY+.5)*drop:
        reason = "no_saturation"
    else:
        reason = "saturated_delay"
        delay = MAX_DELAY
    if trim_applied and not delay:
        reason = "prior_brake"
    out = base.copy()
    out[DECIDE:DECIDE+delay, 7] = -1
    return out, dict(decision=DECIDE, applied=bool(delay), reason=reason,
                     pickup_step=at if len(crossed) else None, trim_applied=bool(trim_applied),
                     delay_steps=delay, open_step=DECIDE+1+delay, gap_estimate_mm=gap,
                     drop_mm_step=drop, predicted_gap_mm=gap-delay*drop,
                     jaw_widths_mm=widths.tolist())
