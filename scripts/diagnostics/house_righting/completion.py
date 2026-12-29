"""Final supported placement in a verified E trajectory. Offline only.

The task score is never overwritten. Distinguish (i) the existing speed-gated
score, (ii) last-window seating with the robot clear and both layers loaded,
and (iii) observed motion of the seated pieces. Inputs are complete episodes
already checked by audit.batch, with the known contact map and 60 Hz clock.
"""
from __future__ import annotations

import numpy as np

from scripts.advanced.house_stability_probe import WINDOW, probe
from scripts.diagnostics.house_replay_data import CONTACTS


def _held(samples):
    counts = np.convolve(samples.astype(int), np.ones(WINDOW, int), "valid")
    return np.r_[np.zeros(WINDOW-1, dtype=bool), counts == WINDOW]


def _span(center, quat):
    # Use the same 31 poses as the existing marker probe for 30 intervals.
    c = np.asarray(center[-WINDOW-1:], float)
    q = np.asarray(quat[-WINDOW-1:], float)
    if c.shape != (WINDOW+1, 3) or not np.isfinite(c).all() or q.shape != (WINDOW+1, 4):
        raise ValueError("Invalid terminal pose data")
    length = np.linalg.norm(q, axis=1, keepdims=True)
    if not (np.abs(length-1) < 1e-3).all():
        raise ValueError("Invalid terminal quaternion")
    q = q / length
    mm = 1000 * np.linalg.norm(c[:, None] - c[None, :], axis=-1).max()
    radians = 2 * np.arccos(np.clip(np.abs(q @ q.T).min(), 0., 1.))
    return float(mm), float(np.degrees(radians))


def measure(trace, *, stacked):
    """Require the final window, not just an earlier transient placement."""
    n = len(trace["step"])
    if (n <= WINDOW or trace["step"][0] != 0
            or not np.array_equal(trace["contact_order"], CONTACTS)):
        raise ValueError("Expected a complete trajectory with known sensors")
    p = probe(trace)
    if (p["supported"] is None or bool(p["original"][-1]) != bool(stacked)
            or np.any(p["original"][:-1])):
        raise ValueError("Missing support evidence or mismatched first strict success")
    # Pair columns 1, 2 are bridge and roof in the audited E sensor layout.
    # Include hand and arm contacts, not just the two fingertip channels.
    force = np.asarray(trace["pair_N"])
    if force.shape != (n, 11, 17, 3) or not np.isfinite(force).all():
        raise ValueError("Missing link contact evidence")
    free = _held(~(force[:, :, 1:3] != 0).any(axis=(1, 2, 3)))
    aligned = _held(p["eligible"])
    seated = aligned & p["supported"] & free
    hits = np.flatnonzero(seated)
    completed = bool(seated[-1])
    # Report the beginning of the final continuous hold only. Dropping the
    # roof invalidates the prior hold, even when its duration exceeded 30.
    terminal = int(np.flatnonzero(~seated)[-1]+1) if completed else None
    result = dict(placed=int(completed), geometry_30=int(aligned[-1]), arm_clear_30=int(free[-1]),
                  placed_first_step=int(hits[0]) if hits.size else None,
                  placed_step=terminal, speed_only=int(completed and not stacked),
                  pose_check=int(completed and p["shadow"][-1]),
                  marker_diameter_mm=float(p["diameter_mm"][-1]) if completed else None,
                  marker_path_mm=float(p["path_mm"][-1]) if completed else None)
    for name in ("red", "green"):
        span, angle = _span(trace[name+"_center_m"], trace[name+"_quat_wxyz"])
        samples = trace[name+"_speed_m_s"][-WINDOW:]
        result[name+"_over_ticks"] = int((samples >= .015).sum())
        result[name+"_span_mm"] = span if completed else None
        result[name+"_span_deg"] = angle if completed else None
    if result["speed_only"] and not (result["red_over_ticks"] or result["green_over_ticks"]):
        raise ValueError("Missing evidence for a speed-only failure")
    return result


def summarize(pairs):
    """Separate the added placement outcome from the two original scores."""
    answer = {}
    for prefix in ("before_", "after_"):
        answer[prefix[:-1]] = {
            key:[row["index"] for row in pairs if row[prefix+key]]
            for key in ("placed", "speed_only", "pose_check", "stacked")}
    for name, before, after in (("gained", 0, 1), ("lost", 1, 0), ("neither", 0, 0), ("both", 1, 1)):
        answer[name] = [r["index"] for r in pairs if (r["before_placed"],r["after_placed"]) == (before, after)]
    return answer
