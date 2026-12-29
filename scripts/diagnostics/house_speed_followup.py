"""CPU diagnostic for 10 archived supported timeouts and two D gap cases.

Read 30 post-step speed magnitudes at 60 Hz and 31 poses. No measured COM
velocity components were saved. Neither the odd/even comparison nor the
six-vertex displacement diagnostics enter the task's success decision.
"""
import argparse
import csv
import hashlib
import io
from pathlib import Path

import numpy as np

from scripts.advanced import house_stability_probe as stability
from scripts.diagnostics import house_replay_data as replay
from scripts.diagnostics.house_passive_stack_audit import motion

BATCHES = {"gt": "yawgt48", "rgb": "yawrgb48", "contour": "yawedge48"}
TIMEOUTS = {"gt": (13, 29, 31, 36), "rgb": (2, 30, 31), "contour": (3, 30, 31)}


def alternation(speed):
    """Strictly separated parities, independent of which tick was higher.

    The share is between-parity variance divided by total variance. Lag
    correlations are Pearson coefficients of the overlapping pairs.
    Constant signals have no defined variance share or correlation.
    """
    s = np.asarray(speed, dtype=float)
    if s.shape != (30,) or not np.isfinite(s).all() or np.any(s < 0):
        raise ValueError("expected 30 nonnegative speed magnitudes")
    a, b = s[::2], s[1::2]
    gap = max(a.min() - b.max(), b.min() - a.max())
    delta = abs(a.mean() - b.mean())
    result = dict(speed_min_mm_s=s.min(), speed_max_mm_s=s.max(),
                  parity_separated=int(gap > 0), parity_mean_gap_mm_s=delta,
                  parity_variance_share=delta**2 / (4 * s.var()) if np.ptp(s) else None)
    for k in (1, 2):
        u, v = s[:-k], s[k:]
        result[f"speed_corr_lag{k}"] = np.corrcoef(u, v)[0, 1] if np.ptp(u) and np.ptp(v) else None
        result[f"speed_diff{k}_rms_mm_s"] = np.sqrt(np.mean((u - v)**2))
    return result


def diagnose(t):
    p = stability.probe(t, dt=float(t["step_dt_s"]))
    n = len(t["step"])
    if n < 31 or t["step"][0] != 0 or p["supported"] is None or not p["supported"][-1]:
        raise ValueError("expected paired start and 30 supported finger-free steps")
    vertices = stability._markers_mm(t, n)[-31:, :6]
    q = stability._pose(t, "red", n)[1][-31:]
    angle = 2 * np.degrees(np.arccos(np.clip(np.abs(q @ q.T).min(), 0, 1)))
    v = t["red_speed_m_s"][-30:]
    other = replay.stacked(dict(t, red_speed_m_s=np.zeros_like(t["red_speed_m_s"])))
    if p["original"][:-1].any() or not other[-30:].all():
        raise ValueError("unexpected earlier success or other failed conditions")
    return dict(steps=n-1, success=int(p["original"][-1]),
                instant_ticks=int(replay.stacked(t)[-30:].sum()),
                red_speed_fail_ticks=int((v >= .015).sum()),
                **alternation(v.astype(float) * 1000), red_rotation_span_deg=angle,
                **{"red_vertex_" + k: x for k, x in motion(vertices / 1000, 60).items()})


def checked_trace(path, sha):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"trace SHA mismatch: {path.name}")
    with np.load(io.BytesIO(data), allow_pickle=False) as t:
        if not np.array_equal(t["contact_order"], replay.CONTACTS):
            raise ValueError("contact order changed")
        return diagnose(dict(t))


def report(yaw_dir, gap_dir, evidence):
    def table(name):
        with (evidence / name).open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    cases = {(9317, m, i): yaw_dir / BATCHES[m] for m, ids in TIMEOUTS.items() for i in ids}
    cases.update({(9403, "rgb", i): gap_dir / "9403" for i in (19, 23)})
    sources = [(9317, r["mode"], r) for r in table("house-passive-timeouts.csv")]
    sources += [(9403, "rgb", r) for r in table("xy-yaw-gap-results.csv")
                if r["seed"] == "9403" and int(r["index"]) in (19, 23)]
    rows = []
    for seed, mode, r in sources:
        i = int(r["index"])
        folder = cases.pop((seed, mode, i), None)
        if folder is None:
            raise ValueError("unexpected or repeated case")
        row = checked_trace(folder / f"ep{i:03d}.npz", r["trace_sha256"])
        expected = int(r.get("success", 0))
        fails = r["red_speed_fail_ticks"] if seed == 9317 else r["red_speed_fail_last30"]
        if (row["steps"] != int(r.get("steps", 1200)) or row["success"] != expected
                or row["red_speed_fail_ticks"] != int(fails) or row["instant_ticks"] != 30 - int(fails)):
            raise ValueError("recorded outcome disagrees with the trace")
        rows.append(dict(seed=seed, mode=mode, index=i, **row, trace_sha256=r["trace_sha256"]))
    if cases:
        raise ValueError("missing published case")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yaw-dir", type=Path, required=True, help="Parent of yawgt48, yawrgb48, yawedge48")
    parser.add_argument("--gap-dir", type=Path, required=True, help="Parent of the 9403 rollout directory")
    parser.add_argument("--evidence-dir", type=Path, default=Path("docs/advanced-level/evidence"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = report(args.yaw_dir, args.gap_dir, args.evidence_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(float(v), 9) if isinstance(v, (float, np.floating)) else v
                             for k, v in row.items()})


if __name__ == "__main__":
    main()
