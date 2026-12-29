"""Offline description of five fixed 24-case E development groups.

Run after rollout. The shared audit is rerun before reading any motion. No
threshold here controls execution or changes the official result. A and B are
logical replicates of the 0 mm RGB protocol. B and C label the 2 mm RGB and
known-placement runs. Each output row is one trial, not an independent scene.

Assumptions: rigid triangular prism, stationary horizontal table, 60 Hz samples.
An ideal uniform prism balancing about its lower base edge would rotate by
atan((height/3)/(thickness/2)). This only defines an analysis window. The data
do not locate roof/table or fingertip/roof contact patches, contain individual
friction forces, or establish sticking, instantaneous slip or a tipping torque.
The terminal recovery window and the official stack are reported separately.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from . import audit

GROUPS = {"a-known-0": ("known", 0), "a-vision-0": ("vision", 0),
          "b-vision-0": ("vision", 0), "b-vision-2": ("vision", 2),
          "c-known-2": ("known", 2)}
IDS = set(range(56, 80))
# Nominal half-dimensions (mm) and local axes from House Assembly success.py.
L, H, W = 35.355, 17.678, 17.695
TABLE = audit.push.p.TABLE * 1000
BALANCE = np.degrees(np.arctan2(2*H/3, W))
WINDOW = 10


def prism(quat, center_mm):
    """Six material points, in the same order for every pose."""
    ridge = audit.rotate(quat, [-2**-.5, 2**-.5, 0])
    long = audit.rotate(quat, [-2**-.5, -2**-.5, 0])
    width = np.cross(ridge, long)
    base = [i*L*long + j*W*width - H*ridge for j in (-1, 1) for i in (-1, 1)]
    top = [j*W*width + H*ridge for j in (-1, 1)]
    vertices = np.stack(base+top, 1) + center_mm[:, None, :]
    turn = np.degrees(np.arcsin(ridge[:, 2].clip(-1, 1)))
    yaw = np.degrees(np.arctan2(long[:, 1], long[:, 0]))
    return vertices, turn, yaw


def advance(vertices, direction):
    """Minimum signed forward displacement (mm) of any one material point.

    Rigid displacement projected onto a fixed axis is affine in material
    coordinates. Its minimum on the prism is attained at a vertex. Summing
    positive minima bounds cumulative forward travel over the selected
    intervals. It does not bound net displacement or contact-patch slip.
    """
    return (np.diff(vertices[:, :, :2], axis=0) @ direction).min(axis=1)


def motion(contacts, center_m, quat, gate, finger, direction):
    """Use samples after the gate through step 440. Zero is unscored."""
    n = audit.K+1
    for data, shape in ((contacts, (n, 7)), (center_m, (n, 3)), (quat, (n, 4)), (direction, (2,))):
        audit.require(np.shape(data)==shape and np.isfinite(data).all(), "incomplete motion")
    audit.require(finger in ("left", "right") and 0 < gate < audit.K, "invalid push")
    audit.same(np.linalg.norm(direction), 1., "push axis", 1e-6)
    vertices, turn, yaw = prism(quat, np.asarray(center_m, float)*1000)
    hit = contacts[:, 3 if finger=="left" else 4] > 0
    hit[:gate+1] = False
    loaded = hit & (contacts[:, 2] > 0)
    # Stop at first crossing even if it tips back later. Both endpoint samples
    # must show fingertip normal reaction and positive roof/table vertical load.
    both = loaded & np.logical_and.accumulate(turn < BALANCE)
    intervals = both[1:] & both[:-1]
    minimum = advance(vertices, direction)
    pre = minimum[intervals]
    axial = np.maximum(0., pre)
    # Project the midpoint of the initially lower base edge onto the push axis.
    # At least one endpoint must be within 0.25 mm of the nominal table plane.
    bottom = int(vertices[gate, :2, 2].mean() > vertices[gate, 2:4, 2].mean())
    edge = vertices[:, 2*bottom:2*bottom+2]
    near = both & (abs(edge[:, :, 2].min(1)-TABLE)<=.25)
    midpoint = edge[:, :, :2].mean(1)
    offset = (midpoint-midpoint[gate]) @ direction
    # Equal-duration comparison: exactly the first ten consecutive intervals
    # from first force. Never splice or stretch an interrupted contact.
    early_mm = early_deg = None
    if hit.any():
        first = int(hit.argmax())
        end = first+WINDOW
        if end < n and intervals[first:end].all():
            early_mm = float(minimum[first:end].clip(0).sum())
            early_deg = float(turn[end])
    return dict(tip_steps=int(hit.sum()), loaded_steps=int(loaded.sum()),
                pre_balance_intervals=len(pre),
                advance_mm=float(axial.sum()) if len(pre) else None,
                advance_minus_010_mm=float((pre-.1).clip(0).sum()) if len(pre) else None,
                first10_mm=early_mm, turn_at_10_deg=early_deg,
                edge_peak_mm=float(offset[near].max()) if near.any() else None,
                peak_turn_deg=float(turn[gate+1:].max()),
                peak_yaw_deg=float(abs((yaw[gate+1:]-yaw[gate]+90)%180-90).max()))


def measure(root, checked):
    # Preserve refusals, gate vetoes and missing contact as distinct outcomes.
    # Undefined quantities are blank, including the first ten if interrupted.
    result = dict(index=checked["index"], righted=checked["righted_at_440"], stacked=checked["stacked"])
    if not checked["pushed"]:
        return dict(result, action="gate_veto" if checked["plan_ok"] else "rejected")
    folder = root/f"ep{checked['index']:03d}"
    row = audit.load(folder/"summary.json")
    path = folder/"trace.npz"
    audit.require(row["trace_sha256"]==audit.yaw.replay.digest(path), "trace changed after audit")
    with np.load(path, allow_pickle=False) as trace:
        stats = motion(*(trace[key][:audit.K+1] for key in ("contacts", "red_center_m", "red_quat_wxyz")),
                       checked["gate_step"], checked["finger"], row["plan"]["push_dir_xy"])
    return dict(result, action="contact" if stats["tip_steps"] else "no_tip_force", **stats)


def group(label, paths, weight, legacy):
    kind, mm = GROUPS[label]
    rows = {}
    for root in paths:
        for checked in audit.batch(root, kind, weight, legacy=legacy, raise_mm=mm):
            index = checked["index"]
            audit.require(index in IDS and index not in rows, "unexpected or duplicate E case")
            rows[index] = dict(group=label, **measure(root, checked))
    audit.require(rows.keys()==IDS, "missing E cases")
    return [rows[i] for i in sorted(IDS)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for label in GROUPS:
        parser.add_argument("--"+label, dest=label, type=Path, nargs="+", required=True, metavar="RUN")
    parser.add_argument("--legacy", action="store_true", help="Require original source manifests")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    audit.require(not args.out.exists(), "fresh output required")
    roots = [p.resolve() for label in GROUPS for p in vars(args)[label]]
    audit.require(len(roots)==len(set(roots)), "a launch directory cannot be reused")
    rows = []
    for label in GROUPS:
        rows.extend(group(label, vars(args)[label], args.model_dir/"model.npz", args.legacy))
    columns = ("group", "index", "action", "righted", "stacked", "tip_steps", "loaded_steps",
               "pre_balance_intervals", "advance_mm", "advance_minus_010_mm", "first10_mm",
               "turn_at_10_deg", "edge_peak_mm", "peak_turn_deg", "peak_yaw_deg")
    with args.out.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k:round(v, 6) if isinstance(v, float) else v for k,v in row.items()})
    print(len(rows), "validated development trials")


if __name__=="__main__":
    main()
