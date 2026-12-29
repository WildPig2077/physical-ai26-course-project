"""Offline teacher diagnostic for 12 paired A-D resets. No policy or rollout.

Run from the checkout root with Python and NumPy. Use --details for per-case
flags. FK measures hand-origin position and full attitude, not contact or a path.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced import house_visual_il as arm
from scripts.diagnostics.house_xy_yaw_reset import apply, unit

# Shared VisualIL v3/v4 reference at rows 215 and 640, rounded to 1e-8 rad.
SEEDS = np.array([
    [-.41463648, .32247447, .13527995, -2.30281106, -.08288235, 2.62026106, 2.14095759],
    [-.28832554, .18910070, .28595462, -2.36808418, -.08776352, 2.54743990, 2.41894204],
])
# Local center, local long axis, hand-origin Z offset (m). See success.py and
# HouseAssemblyStateMachine. No correction for the unknown post-lift grasp.
OBJECTS = (
    ("red_block", [-.019756, .004291, .000128], [-1., -1., 0.], .1034+.002),
    ("green_block", [.015462, .005959, .001876], [0., 0., 1.], .1034+.019277+.017678+.004),
)


def targets(rows):
    """Use measured 5-step poses. Unwrap near the requested angle across zero."""
    positions, yaws = [], []
    for row in rows:
        state = row["state"]
        if state["warmup_steps"] != 5:
            raise ValueError("Expected the common five-step start")
        for name, center, axis, dz in OBJECTS:
            q = unit(state["object_quat_wxyz"][name])
            point = np.asarray(state["object_position"][name]) + apply(q, center)
            v = apply(q, axis)
            measured = np.degrees(np.arctan2(v[1], v[0]))
            requested = row["goals"][name]["yaw_deg"]
            yaw = requested + (measured-requested+180) % 360 - 180
            step = row["measured"]["step5"][name]
            if (not np.allclose(point, step["center_m"], atol=1e-8, rtol=0)
                    or not abs(yaw-requested-step["directed_yaw_error_deg"]) < 1e-6
                    or row["goals"][name]["roll_deg"] != 0):
                raise ValueError("Not a verified upright step-5 pose")
            # Nominal base origin (3.3, .35, .28) and +90 degree yaw.
            x, y, z = point
            positions.append([y-.35, 3.3-x, z-.28+dz])
            yaws.append(yaw)
    return np.array(positions), np.array(yaws)


def rotation(yaw):
    """Rz(yaw - 90) Rx(180) Rz(45) for the FK frame before the hand twist."""
    phi = np.deg2rad(yaw-135)
    c, s = np.cos(phi), np.sin(phi)
    z = np.zeros_like(c)
    return np.stack([c, s, z, s, -c, z, z, z, z-1], axis=-1).reshape(-1, 3, 3)


def check(q, p, yaw):
    actual, R = arm.forward(q)
    cosine = (np.einsum("nij,nij->n", R, rotation(yaw))-1)/2
    angle = np.degrees(np.arccos(np.clip(cosine, -1, 1)))
    mm = np.linalg.norm(actual-p, axis=-1)*1000
    margin = np.degrees(np.minimum(q-arm._LOW, arm._HIGH-q).min(axis=-1))
    return (mm <= .1) & (angle <= .1) & (margin >= 0), mm, angle, margin


def equivalent(q0, yaw):
    """Enumerate half turns. Prefer shortest unwrapped transfer, then joint margin."""
    angles = (yaw[:, None] + 180*np.arange(-2, 3)).reshape(-1, 2, 5)
    wrist = q0[:, 6].reshape(-1, 2, 1) - np.deg2rad(angles)
    room = np.minimum(wrist-arm._LOW[6], arm._HIGH[6]-wrist)
    margin = np.minimum(room[:, 0, :, None], room[:, 1, None, :])
    turn = np.abs(angles[:, 1, None, :] - angles[:, 0, :, None])
    valid = margin >= 0
    cost = np.where(valid, turn, np.inf)
    near = cost <= cost.min(axis=(1, 2), keepdims=True) + 1e-8
    best = np.where(near, margin, -np.inf).reshape(-1, 25).argmax(axis=1)
    take = np.column_stack([best//5, best%5])
    return np.take_along_axis(angles, take[:, :, None], axis=2).reshape(-1)


def solve_seven(q0, p, yaw):
    """Bounded multi-start DLS for each directed angle, without half-turn swaps."""
    best = np.full_like(q0, np.nan)
    score = np.full(len(q0), np.inf)
    for elbow in (0, 60, -60):
        for wrap in (0, -360, 360):
            q = q0.copy()
            q[:, 0] += np.radians(elbow)
            q[:, 2] -= np.radians(elbow)
            q[:, 6] += np.radians(wrap-yaw)
            q = np.clip(q, arm._LOW, arm._HIGH)
            for _ in range(2):
                q = arm.decode(q, p, rotation(yaw))
            ok = check(q, p, yaw)[0]
            cost = np.max(abs(q-q0), axis=1)
            update = ok & (cost < score)
            best[update], score[update] = q[update], cost[update]
    return best


def solve(rows):
    p, yaw = targets(rows)
    q0 = arm.decode(np.tile(SEEDS, (len(rows), 1)), p, rotation(yaw*0))
    if not check(q0, p, yaw*0)[0].all():
        raise ValueError("Failed to establish a zero-yaw reference")
    shortest = (yaw + 90) % 180 - 90
    eq = equivalent(q0, shortest)

    def wrist(delta):
        q = q0.copy()
        q[:, 6] += np.radians(delta)
        return q

    summary = {}
    labels = np.array([r["variant"] for r in rows])
    details = [dict(family=r["family"], variant=r["variant"]) for r in rows]
    for name, q, goal in (("literal_plus", wrist(yaw), yaw), ("direct_minus", wrist(-yaw), yaw),
                          ("shortest_fixed", wrist(-shortest), shortest),
                          ("equivalent", wrist(-eq), eq), ("directed_seven", solve_seven(q0, p, shortest), shortest)):
        ok, mm, angle, room = check(q, p, goal)
        legal = (room >= 0).reshape(-1, 2).all(axis=1)
        if name == "literal_plus":
            opposite, _, alt_angle, _ = check(q, p, goal+180)
            ok |= opposite
            angle = np.minimum(angle, alt_angle)
        pair = ok.reshape(-1, 2).all(axis=1)
        jump = np.abs(np.diff(np.degrees(q[:, 6].reshape(-1, 2)), axis=1)).ravel()
        summary[name] = dict(pairs_by_group={t: int(pair[labels == t].sum()) for t in "ABCD"},
                             pairs_in_bounds=int(legal.sum()), valid_pairs=int(pair.sum()),
                             valid_pick_place=ok.reshape(-1, 2).sum(axis=0).tolist(),
                             j7_difference_over_180=int((pair & (jump > 180)).sum()),
                             max_j7_difference_deg=float(jump[pair].max()) if pair.any() else None,
                             worst_mm=float(mm[ok].max()) if ok.any() else None,
                             worst_deg=float(angle[ok].max()) if ok.any() else None,
                             min_margin_deg=float(room[ok].min()) if ok.any() else None)
        for i, item in enumerate(details):
            item[name] = dict(pair=bool(pair[i]), j7_deg=[
                float(x) if np.isfinite(x) else None for x in np.degrees(q[2*i:2*i+2, 6])])
    raw_turn = np.abs(np.diff(yaw.reshape(-1, 2), axis=1))
    return dict(scope="Endpoint diagnostic only", methods=summary,
                reference_j7_range_deg=np.degrees([q0[:, 6].min(), q0[:, 6].max()]).tolist(),
                direct_yaw_difference_over_90=int((raw_turn > 90).sum()),
                max_direct_yaw_difference_deg=float(raw_turn.max()),
                max_equivalent_yaw_difference_deg=float(np.abs(np.diff(eq.reshape(-1, 2), axis=1)).max()),
                details=details)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    raw = args.observations.read_bytes()
    rows = [r for r in map(json.loads, raw.splitlines()) if r["variant"] in tuple("ABCD")]
    expected = [(f"xy_yaw_pilot_{i:02d}", k) for i in range(12) for k in "ABCD"]
    if [(r["family"], r["variant"]) for r in rows] != expected:
        raise ValueError("Expected 12 ordered families, each with A through D")
    result = solve(rows)
    result["observations_sha256"] = hashlib.sha256(raw).hexdigest()
    if not args.details:
        result.pop("details")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
