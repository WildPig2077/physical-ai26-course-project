"""CPU diagnostics for camera-free passive drops, not task scores.

The last 0.5 s uses end-of-tick velocities and forces, plus one preceding
position for the first interval. Chord lengths do not measure peak speed.
The original 60 Hz policy traces only locate vertices, not the measured COM.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.advanced.house_stability_probe import _markers_mm
from scripts.diagnostics import house_passive_stack as launch
from scripts.diagnostics import house_replay_data as replay
from scripts.diagnostics import house_xy_yaw_audit as yaw
from scripts.diagnostics.house_xy_yaw_audit import require


def motion(xyz_m, hz):
    """One COM or several vertices. Maxima over vertices may differ by metric."""
    xyz = np.asarray(xyz_m, dtype=float).reshape(hz // 2 + 1, -1, 3) * 1000
    step = np.linalg.norm(np.diff(xyz, axis=0), axis=-1)
    return dict(chord_peak_mm_s=step.max() * hz, sampled_path_max_mm=step.sum(axis=0).max(),
                net_max_mm=np.linalg.norm(xyz[-1] - xyz[0], axis=-1).max(),
                span_max_mm=np.linalg.norm(xyz[:, None] - xyz[None], axis=-1).max())


def window(t, hz):
    w = hz // 2
    c = t["contacts"][-w:]
    support = (c[:, :2] > 0).all(axis=1) & (c[:, 2:6] == 0).all(axis=1)
    row = dict(hz=hz, window_ticks=w, supported_free_ticks=int(support.sum()),
               wall_peak_N=c[:, 6].max(), roof_bridge_median_N=np.median(c[:, 0]),
               bridge_table_median_N=np.median(c[:, 1]), instant_ticks=int(replay.stacked(t)[-w:].sum()),
               final_planar_mm=1000 * t["planar_error_m"][-1], final_yaw_error_deg=t["yaw_align_deg"][-1])
    for name in ("red", "green"):
        v = t[name + "_speed_m_s"][-w:]
        row[name + "_reported_peak_mm_s"] = float(v.max()) * 1000
        row[name + "_speed_fail_ticks"] = int((v >= .015).sum())
    return row


def passive_trace(t, hz):
    n, w = 2 * hz, hz // 2
    shapes = dict(step=(n,), target=(8,), contacts=(n, 7), q=(n, 9), red=(n, 13), green=(n, 13),
                  red_center_w=(n, 3), green_center_w=(n, 3), **{k: (n,) for k in replay.MEASURES})
    require(t.keys() == shapes.keys() and all(t[k].shape == shape and np.isfinite(t[k]).all()
                                             for k, shape in shapes.items()), "trace fields")
    require(np.array_equal(t["step"], np.arange(1, n + 1)) and t["measurement_valid"].all(), "ticks")
    home = np.deg2rad([0, -34, 0, -135, 0, 90, 45])
    require(np.allclose(t["target"], np.r_[home, 1], atol=1e-6, rtol=0)
            and np.allclose(t["q"], np.r_[home, .04, .04], atol=1e-6, rtol=0)
            and np.allclose(t["finger_open_sum_m"], .08, atol=1e-6), "stationary open")
    delta = t["red_center_w"] - t["green_center_w"]
    # The score measures offsets in the bridge frame, which can tilt.
    require(np.allclose(t["planar_error_m"], np.hypot(t["span_offset_m"], t["thick_offset_m"]), atol=1e-7)
            and np.allclose(np.hypot(t["planar_error_m"], t["up_offset_m"]),
                            np.linalg.norm(delta, axis=1), atol=1e-7), "centre offsets")
    row = window(t, hz)
    row.update(first_planar_mm=1000 * t["planar_error_m"][0], first_yaw_error_deg=t["yaw_align_deg"][0])
    for name in ("red", "green"):
        state = t[name]
        require(np.allclose(np.linalg.norm(state[:, 3:7], axis=1), 1, atol=1e-5) and
                np.allclose(np.linalg.norm(state[:, 7:10], axis=1), t[name + "_speed_m_s"],
                            atol=1e-7, rtol=1e-6), name + " COM state")
        for key, value in motion(state[-w-1:, :3], hz).items():
            row[name + "_com_" + key] = value
    return row


def source(path, sha):
    # LF / CRLF checkout only. No substitutions to the recorded script.
    data = path.read_bytes().replace(b"\r\n", b"\n")
    require(sha in {hashlib.sha256(b).hexdigest() for b in (data, data.replace(b"\n", b"\r\n"))}, path.name)


def passive(root):
    geometry, cfg = yaw.constants()
    rows, protocols = [], []
    for hz in (60, 120):
        folder = root / f"pass{hz}"
        meta = json.loads((folder / "summary.json").read_bytes())
        require(meta["seed"] == 9317 and meta["hz"] == hz and meta["dt"] == 1/hz and meta["seconds"] == 2
                and meta["control"] == "stationary open" and meta["gap_m"] == .003
                and meta["contacts"] == list(replay.CONTACTS), "passive protocol")
        source(Path(launch.__file__), meta["program"])
        source(yaw.SIM / "success.py", meta["score"])
        deps = [Path(x.__file__) for x in (launch.reset, launch.reset.pilot, launch.reset.replay)]
        for path in deps + [yaw.SIM / "startup.py"]:
            source(path, meta["sources"][path.name])
        require(meta["physic_flags"] == dict(solver_type=1, min_position_iteration_count=1,
                max_position_iteration_count=255, min_velocity_iteration_count=0,
                max_velocity_iteration_count=255), "solver settings")
        protocols.append((meta["device"], meta["program"], meta["score"], meta["sources"]))
        require([r["index"] for r in meta["cases"]] == list(range(3, 48, 4)), "D cases")
        for r in meta["cases"]:
            i = r["index"]
            family, variant, _, angle, _ = yaw.CASES[i]
            gc = np.r_[family["green_center_xy_m"], .364 + .019277]
            rc = gc + [0., 0., .019277 + .017678 + .003]
            require(variant == "D" and r["seed"] == family["family_seed"] and r["yaw_deg"] == angle,
                    "D placement")
            for name, centre, quat in (("red_block", rc, cfg.RED_FLAT_BASE_ROT_WXYZ),
                                       ("green_block", gc, cfg.GREEN_FLAT_TOP_ROT_WXYZ)):
                expected = launch.command(centre, angle, quat, *geometry[name])
                require(np.allclose(r["targets"][name], expected, rtol=0, atol=1e-9), "drop target")
            path = folder / f"ep{i:03d}.npz"
            require(r["trace"] == path.name and r["sha256"] == replay.digest(path), "trace digest")
            with np.load(path, allow_pickle=False) as t:
                row = passive_trace(dict(t), hz)
            rows.append(dict(index=i, target_yaw_deg=angle, **row, trace_sha256=r["sha256"]))
    require(protocols[0] == protocols[1], "unmatched passive batches")
    return rows


def timeouts(root, model_dir):
    """Verify all 144 original trials before selecting supported timeouts."""
    require(replay.digest(model_dir / "model.npz") == yaw.run.FROZEN[4][0], "v4 model digest")
    model = yaw.run.student.VisualIL(model_dir, expected_version=4).model
    geometry, _ = yaw.constants()
    rows, sources, batches = [], [], []
    for mode, name in (("gt", "yawgt48"), ("rgb", "yawrgb48"), ("contour", "yawedge48")):
        folder = root / name
        batch, hashes = yaw.read_run(mode, folder, model, False)
        batches.append(batch)
        sources.append(hashes)
        for r in json.loads((folder / "summary.json").read_bytes())["episodes"]:
            if r["termination_reason"] != "timeout" or r["last_terminal_support_steps"] != 30:
                continue
            i = r["episode"]
            t = yaw.verify_trace(folder, r)
            row = window(t, 60)
            # Diagnostic isolation only. Never replace the recorded task outcome.
            other = replay.stacked(dict(t, red_speed_m_s=np.zeros_like(t["red_speed_m_s"])))
            row["other_conditions_ticks"] = int(other[-30:].sum())
            vertices = _markers_mm(t, len(t["step"]))[-31:, :6]
            row.update({"red_vertex_" + k: v for k, v in motion(vertices / 1000, 60).items()})
            family, _, _, angle, _ = yaw.CASES[i // 4 * 4 + 3]
            gc, gy = yaw.run.actual(t["green_position"][-1], t["green_quat_wxyz"][-1], geometry["green_block"])
            row["bridge_vs_D_xy_mm"] = np.linalg.norm(gc[:2] - family["green_center_xy_m"]) * 1000
            row["bridge_vs_D_yaw_deg"] = yaw.run.vision.angle_error(gy, angle)
            rows.append(dict(mode=mode, index=i, variant=r["variant"], termination="timeout",
                             **row, trace_sha256=r["trace_sha256"]))
    require(sources[0] == sources[1] == sources[2] and len(yaw.merge(*batches)) == 144, "original batches")
    require(len(rows) == 10, "expected the original ten supported timeouts")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--passive-dir", type=Path, required=True, help="Parent of pass60 and pass120")
    parser.add_argument("--yaw-dir", type=Path, help="Parent of yawgt48, yawrgb48 and yawedge48")
    parser.add_argument("--model-dir", type=Path, help="Frozen v4 directory for original policy trials")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    require(bool(args.yaw_dir) == bool(args.model_dir), "supply --yaw-dir and --model-dir together")
    outputs = {"house-passive-stack.csv": passive(args.passive_dir)}
    if args.yaw_dir:
        outputs["house-passive-timeouts.csv"] = timeouts(args.yaw_dir, args.model_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    require(not any((args.out_dir / name).exists() for name in outputs), "use new output paths")
    for name, rows in outputs.items():
        with (args.out_dir / name).open("x", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            for row in rows:
                writer.writerow({k: round(float(x), 9) if isinstance(x, (float, np.floating)) else x
                                 for k, x in row.items()})
        print(name, len(rows), replay.digest(args.out_dir / name))


if __name__ == "__main__":
    main()
