"""Bound the common J1/J3 mode only for off-pad visual reseats.

At 236 use the observed ridge direction and the measured pad hull. When the
inner pad already covers the ridge, keep the complete reseat unchanged.
Otherwise track its existing references with a bounded common PD term. The
feedback has no object-state inputs and ends before lifting away.
"""
from __future__ import annotations

import numpy as np

from . import gate_adjust, push, ridge_reseat as seat

START = seat.lift.STEP
END = START + seat.ALIGN + seat.PRESS
J = gate_adjust.J
MAX_RAD = 2 * gate_adjust.LIMIT_RAD
PAD = (abs(push._FINGER[:, 1]) < .00015) & (push._FINGER[:, 2] > .050)


def _tracking(q9, before, chain, plan, initial, obs):
    u = push._axes(obs["yaw_change_deg"])[:2,:2].T @ plan["ridge_dir_xy"]
    a = np.radians(obs["turn_deg"])
    pivot = np.asarray(obs["xy_mm"]) + .5*u*(-seat.lift.HEIGHT_MM*np.cos(a)+seat.lift.WIDTH_MM*np.sin(a))
    h = push._hulls(q9)[1][int(plan["active"]=="right")][0, PAD, :2]
    x = (1000*h-pivot) @ [u[1], -u[0]]
    miss = float(max(x.min(), -x.max(), 0.))
    info = dict(enabled=False, outside_mm=miss)
    if not miss:
        return dict(info, reason="covered")
    # Reserve even a full change of sign on adjacent position commands.
    # Screen both extreme offsets with the same nominal geometry as v2.
    path = chain[:END-START]
    rate = abs(np.diff(np.vstack((before, path, chain[END-START])), axis=0)[:, J]).max(0)
    if ((rate+2*MAX_RAD)*60 > push.p.LIMIT[J]).any():
        return dict(info, reason="rate")
    checks = {}
    try:
        for name, bias in (("negative", -MAX_RAD), ("positive", MAX_RAD)):
            shifted = path.copy()
            shifted[:, J] += bias
            checks[name] = seat._check(q9, before, shifted, u, pivot, initial, plan["active"])
    except ValueError as exc:
        return dict(info, reason="clearance", error=str(exc))
    return dict(info, enabled=True, reason="off_pad", bounds=checks)


def choose(stroke, leave, offset, q9, plan, initial, rgb, camera):
    amended, withdrawal, event = seat.choose(stroke, leave, offset, q9, plan, initial, rgb, camera)
    if event["applied"]:
        chain = np.vstack((amended[offset:], withdrawal))
        event["tracking"] = _tracking(q9, stroke[offset-1], chain, plan, initial, event["observation"])
    return amended, withdrawal, event


def adjust(cmd, previous, ref, q, v, current, event):
    """Equal correction preserves the differential command. No change to grip."""
    if not START <= current < END or not event.get("tracking", {}).get("enabled"):
        return cmd
    error = previous[J] - q[J]
    velocity_error = 60*(ref[J]-previous[J]) - v[J]
    delta = np.clip(3.*error.mean() + .6*velocity_error.mean(), -MAX_RAD, MAX_RAD)
    out = cmd.copy()
    out[J] += delta
    if not np.isfinite(delta) or not np.all((out[J] > push.p.arm._LOW[J]) & (out[J] < push.p.arm._HIGH[J])):
        raise ValueError("Ridge feedback joint limit")
    return out
