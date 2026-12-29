"""CPU audit of order-reversed passive 2 x 2 drops. No scoring changes."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from scripts.diagnostics import house_offcenter_stack as drop
from scripts.diagnostics import house_passive_stack_audit as base
from scripts.diagnostics.house_xy_yaw_audit import require

reference = base.yaw.run
EXTRA = {name + suffix: width for name in ("red", "green")
         for suffix, width in (("_position", 3), ("_quat_wxyz", 4))}


def axial_mean(deg):
    z = np.mean(np.exp(2j*np.deg2rad(deg)))
    require(np.isfinite(z) and abs(z) > 1e-10, "undefined axial direction")
    return float(np.degrees(np.angle(z))/2)


def relative(t, geometry):
    def pose(color):
        return reference.actual(t[color+"_position"], t[color+"_quat_wxyz"], geometry[color+"_block"])

    red, ry = pose("red")
    green, gy = pose("green")
    return red, green, gy, (ry-gy+90) % 180-90


def check_reference(path):
    """Reconstruct the fixed geometry only if the original 9403-19 trace is available."""
    require(drop.digest(path) == drop.TRACE, "reference digest")
    with np.load(path, allow_pickle=False) as f:
        require(f["case_seed"].item() == drop.FAMILY and np.array_equal(f["step"], np.arange(1201)),
                "reference identity")
        t = {k: f[k][-30:] for k in EXTRA}
        v = f["red_speed_m_s"][-30:]
    red, green, gy, delta = relative(t, base.yaw.constants()[0])
    observed = np.r_[green.mean(0)[:2], axial_mean(gy) % 180, (red-green).mean(0)[:2], axial_mean(delta)]
    expected = np.r_[drop.BRIDGE_XY, drop.BRIDGE_DEG, drop.OFFSET_XY, drop.OFFSET_DEG]
    require(np.allclose(observed, expected, rtol=0, atol=1e-10), "reference geometry")
    print("Reference mean bridge XY/yaw, roof XY/yaw relative to bridge", observed.tolist())
    print("Reference red speed", alternation(v))


def alternation(v):
    """Velocity magnitudes at odd and even physics ticks, plus threshold crossings."""
    require(v.ndim == 1 and len(v) >= 2 and len(v) % 2 == 0 and np.isfinite(v).all(), "speed sequence")
    rejected = v >= .015
    return dict(odd_mean_mm_s=float(v[::2].astype(float).mean()*1000),
                even_mean_mm_s=float(v[1::2].astype(float).mean()*1000),
                threshold_changes=int(np.count_nonzero(rejected[1:] != rejected[:-1])))


def row(trace, hz, condition, reverse, geometry):
    w = hz // 2
    require(all(trace[k].shape == (2*hz, d) and np.isfinite(trace[k]).all() for k, d in EXTRA.items()),
            "pose samples")
    red, green, _, yaw = relative(trace, geometry)
    for name, centre in (("red", red), ("green", green)):
        require(np.allclose(centre, trace[name+"_center_w"], atol=1e-6, rtol=0)
                and np.allclose(np.linalg.norm(trace[name+"_quat_wxyz"], axis=1), 1, atol=1e-5),
                name + " geometry")
    stats = base.passive_trace({k:v for k, v in trace.items() if k not in EXTRA}, hz)
    require(not np.any(trace["contacts"][:, 3:]), "hand or wall contact")
    offset = 1000 * (red - green)
    dx, dy, angle = drop.placement(condition)
    result = dict(hz=hz, order="reverse" if reverse else "forward", condition=condition,
                  target_dx_mm=1000*dx, target_dy_mm=1000*dy, target_yaw_deg=angle,
                  first_dx_mm=offset[0, 0], first_dy_mm=offset[0, 1], first_yaw_deg=yaw[0],
                  mean_dx_mm=offset[-w:, 0].mean(), mean_dy_mm=offset[-w:, 1].mean(),
                  mean_yaw_deg=axial_mean(yaw[-w:]), **alternation(trace["red_speed_m_s"][-w:]))
    for key in ("window_ticks", "supported_free_ticks", "instant_ticks", "roof_bridge_median_N",
                "bridge_table_median_N", "red_reported_peak_mm_s", "green_reported_peak_mm_s",
                "red_speed_fail_ticks", "green_speed_fail_ticks", "red_com_chord_peak_mm_s",
                "red_com_sampled_path_max_mm", "red_com_span_max_mm", "red_com_net_max_mm"):
        result[key] = stats[key]
    return result


def verify(root):
    geometry, cfg = base.yaw.constants()
    rows, protocols = [], []
    for hz in (60, 120):
        for reverse in (False, True):
            folder = root / (str(hz) + ("-reverse" if reverse else "-forward"))
            data = json.loads((folder/"summary.json").read_bytes())
            require(data["seed"] == 9403 and data["source_trace_sha256"] == drop.TRACE
                    and data["reverse"] is reverse and data["rankable"] is False and data["hz"] == hz
                    and data["dt"] == 1/hz and data["seconds"] == 2 and data["gap_m"] == .003
                    and data["control"] == "stationary open" and data["contacts"] == list(drop.CONTACTS),
                    "passive protocol")
            require(data["physic_flags"] == dict(solver_type=1, min_position_iteration_count=1,
                    max_position_iteration_count=255, min_velocity_iteration_count=0,
                    max_velocity_iteration_count=255), "solver settings")
            base.source(Path(drop.__file__), data["program"])
            base.source(base.yaw.SIM/"success.py", data["score"])
            deps = [Path(m.__file__) for m in (drop.passive, drop.reset, drop.reset.pilot, drop.reset.replay)]
            for src in deps + [base.yaw.SIM/"startup.py"]:
                base.source(src, data["sources"][src.name])
            protocols.append((data["device"], data["sources"], data["program"], data["score"]))
            order = drop.ORDER[::-1] if reverse else drop.ORDER
            require([r["condition"] for r in data["cases"]] == list(order), "condition order")
            for i, r in enumerate(data["cases"]):
                name = r["condition"]
                dx, dy, angle = drop.placement(name)
                gc = np.r_[drop.BRIDGE_XY, .364+.019277]
                rc = gc + [dx, dy, .019277+.017678+.003]
                for block, centre, yaw, quat in (
                        ("green_block", gc, drop.BRIDGE_DEG, cfg.GREEN_FLAT_TOP_ROT_WXYZ),
                        ("red_block", rc, drop.BRIDGE_DEG+angle, cfg.RED_FLAT_BASE_ROT_WXYZ)):
                    target = drop.passive.command(centre, yaw, quat, *geometry[block])
                    require(np.allclose(r["targets"][block], target, rtol=0, atol=1e-9), "drop target")
                p = folder/f"ep{i:03d}.npz"
                require(r["index"] == i and r["seed"] == drop.FAMILY and r["trace"] == p.name
                        and r["sha256"] == drop.digest(p), "trace identity")
                with np.load(p, allow_pickle=False) as trace:
                    result = row(dict(trace), hz, name, reverse, geometry)
                rows.append(dict(result, trace_sha256=r["sha256"]))
    require(all(p == protocols[0] for p in protocols), "different sources or device")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--reference-trace", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.reference_trace:
        check_reference(args.reference_trace)
    rows = verify(args.root)
    with args.out.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: round(float(v), 9) if isinstance(v, (float, np.floating)) else v
                             for k, v in r.items()})
    print("Passive diagnostics", len(rows), drop.digest(args.out))


if __name__ == "__main__":
    main()
