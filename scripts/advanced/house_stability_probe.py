"""Offline, non-scoring House Assembly stillness comparison at 60 Hz.

``probe(dict(np.load(path)))`` takes one episode. All returned arrays align to
``step``. The paired start (step zero) is unscored. A replay's first row is
already the state after command 1. No interpolation or future samples are used.

The original result is authoritative. The shadow rule replaces ONLY the two
speed gates with a 30-interval pose test. Physical support is a separate check.
"""
from __future__ import annotations

import numpy as np

from scripts.diagnostics.house_replay_data import CONTACTS, MEASURES, stacked

WINDOW = 30
# Candidate engineering limits, not measured accuracy or an official standard.
# 15 mm/s at 60 Hz gives a one-step motion budget. Apply that budget to
# the span of the full hold. Limit repeated travel to one seating tolerance.
DIAMETER_MM = 15.0 / 60
PATH_MM = 1.0

# Same USD root-local frames as success.py. Six roof vertices and eight
# bridge bounding-box corners witness translation and rotation. The latter
# are pose markers, not a filled collision proxy for the arch.
_A = 2**-.5
_LONG = np.array([-_A, -_A, 0.])
_UP = np.array([-_A, _A, 0.])
_WIDTH = np.cross(_UP, _LONG)
_ROOF = np.array([
    i*.035355*_LONG + j*.017695*_WIDTH - .017678*_UP for i in (-1, 1) for j in (-1, 1)
] + [j*.017695*_WIDTH + .017678*_UP for j in (-1, 1)]) + [-.019756, .004291, .000128]
_BRIDGE = np.array([
    [0., 0., i*.03213] + j*.019277*np.array([.31717777, -.94836610, 0.])
    + k*.019277*np.array([-.94836610, -.31717777, 0.])
    for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)
]) + [.015462, .005959, .001876]


def _rotate(q, points):
    v = q[:, None, 1:]
    return points + 2*np.cross(v, q[:, None, :1]*points + np.cross(v, points))


def _pose(trace, name, n):
    if name + "_block" in trace:
        raw = np.asarray(trace[name + "_block"])
        if raw.shape not in ((n, 7), (n, 13)):
            raise ValueError(f"Bad {name} replay pose shape")
        pos, quat = raw[:, :3], raw[:, 3:7]
    else:
        pos, quat = (np.asarray(trace.get(name + key)) for key in ("_position", "_quat_wxyz"))
    if (pos.shape != (n, 3) or quat.shape != (n, 4) or not np.isfinite(pos).all()
            or not np.isfinite(quat).all()):
        raise ValueError(f"Missing or invalid {name} poses")
    norm = np.linalg.norm(quat.astype(float), axis=1, keepdims=True)
    if np.any(np.abs(norm-1) >= 1e-3):
        raise ValueError(f"Invalid {name} quaternion")
    return pos.astype(float)[:, None, :], quat / norm


def _markers_mm(trace, n):
    p, q = _pose(trace, "red", n)
    g, h = _pose(trace, "green", n)
    roof = p + _rotate(q, _ROOF)
    bridge = g + _rotate(h, _BRIDGE)
    # Inverse bridge rotation. A fixed translation from its USD origin to
    # its geometric center cancels in every pairwise distance.
    relative = _rotate(h * [1, -1, -1, -1], roof - g)
    return np.concatenate((roof, bridge, relative), axis=1) * 1000


def _motion(markers):
    """Cover all 30 motion intervals using the pre-window pose and 30 post-step poses."""
    n = len(markers)
    diameter = np.full(n, np.nan)
    path = np.full(n, np.nan)
    if n <= WINDOW:
        return diameter, path
    p = markers
    section = slice(WINDOW, n)
    # Per-marker path, not a sum over different points. Do not allow
    # oscillations to disappear through net displacement or cancellation.
    segments = np.linalg.norm(np.diff(p, axis=0), axis=-1)
    view = np.lib.stride_tricks.sliding_window_view
    path[section] = view(segments, WINDOW, axis=0).sum(axis=-1).max(axis=1)
    diameter[section] = 0.
    # Each lag supplies all pairs of samples at that spacing. This avoids
    # allocating a full [windows, 31, 31, points, xyz] array.
    for lag in range(1, WINDOW+1):
        distances = np.linalg.norm(p[lag:]-p[:-lag], axis=-1).max(axis=1)
        maximum = view(distances, WINDOW+1-lag).max(axis=1)
        np.maximum(diameter[section], maximum, out=diameter[section])
    return diameter, path


def _hold(ok):
    step = np.arange(1, len(ok)+1)
    return step - np.maximum.accumulate(np.where(ok, 0, step)) >= WINDOW


def _support(trace, step):
    n = len(step)
    if "contacts" in trace:
        raw = np.asarray(trace["contacts"])
        if raw.shape != (n, len(CONTACTS)):
            raise ValueError("Expected one sample of each CONTACTS field per step")
        readings = raw.T[:6]
    elif any(k in trace for k in CONTACTS[:6]):
        readings = [np.asarray(trace.get(k)) for k in CONTACTS[:6]]
    else:
        return None
    if any(v.shape != (n,) or not np.isfinite(v).all() for v in readings):
        raise ValueError("Incomplete support evidence")
    a, b, c, left, right, bridge = readings
    return _hold((step > 0) & (a > 0) & (b > 0) & (c == 0)
                 & (left == 0) & (right == 0) & (bridge == 0))


def probe(trace, *, dt=1/60):
    """Return per-step original, shadow, eligibility, support and diagnostic arrays.

    ``eligible`` is instantaneous and excludes speeds. ``original``, ``shadow``,
    ``envelope`` and ``supported`` cover the latest 30 scored samples. Missing
    contacts give ``supported=None``. Unknown physical support is not a pass.
    Motion from step t-30 through t needs 31 poses. Where that first pose is
    missing the motion values are NaN and neither position rule can pass.
    """
    step = np.asarray(trace.get("step"))
    if (step.ndim != 1 or not len(step) or step.dtype.kind not in "iu"
            or step[0] not in (0, 1) or not np.array_equal(step, int(step[0]) + np.arange(len(step)))):
        raise ValueError("Expected distinct contiguous step numbers starting at 0 or 1")
    if not np.isclose(dt, 1/60, atol=1e-9, rtol=0) or not np.isclose(
            trace.get("step_dt_s", dt), dt, atol=1e-9, rtol=0):
        raise ValueError("Expected 60 Hz")
    n = len(step)
    if "episode_step" in trace:
        tick = np.asarray(trace["episode_step"])
        if tick.shape != (n,) or not np.array_equal(tick, tick[0] + np.arange(n)):
            raise ValueError("Discontinuous episode clock")
    for key, expected in (("measurement_valid", 1), ("done", 0)):
        if key in trace and (np.shape(trace[key]) != (n,) or not (np.asarray(trace[key]) == expected).all()):
            raise ValueError(f"Unusable episode: {key}")
    m = {k: np.asarray(trace.get(k)) for k in MEASURES if k != "measurement_valid"}
    for key, value in m.items():
        if value.shape != (n,) or value.dtype.kind not in "fiu" or not np.isfinite(value).all():
            raise ValueError(f"Invalid or missing {key}")
    if any((m[k] < 0).any() for k in ("red_speed_m_s", "green_speed_m_s", "green_tilt_deg",
                                      "red_tilt_deg", "yaw_align_deg", "planar_error_m")):
        raise ValueError("Negative speed, angle or planar distance")
    active = step > 0
    zero = np.zeros(n)
    eligible = active & stacked(dict(m, red_speed_m_s=zero, green_speed_m_s=zero))
    diameter, path = _motion(_markers_mm(trace, n))
    envelope = _hold(eligible) & (diameter < DIAMETER_MM)
    return dict(original=_hold(active & stacked(m)), shadow=envelope & (path < PATH_MM),
                eligible=eligible, supported=_support(trace, step), envelope=envelope,
                diameter_mm=diameter, path_mm=path)
