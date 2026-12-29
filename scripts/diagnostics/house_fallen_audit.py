"""Audit all 27 free-settling starts and optionally export one CSV row per scene.

Step 0 has no solver measurement. Steps 1..5 are the open-grip warmup.
A positive table Z force counts as support at each of steps 6..125. The first
quaternion deviation >10 degrees describes tipping only. Contact and accurate
orientation are reported separately. No righting or stacking was attempted.

python scripts/diagnostics/house_fallen_audit.py outputs/advanced/fallen --csv fallen-starts.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.diagnostics import house_fallen_start as run
from scripts.diagnostics.house_fallen_start import BLOCKS, CONTACTS, check, digest, geo

SIM = Path(__file__).resolve().parents[2] / "packages/simulator/src/simulator/tasks/house_assembly"
HANDS = {"panda_hand", "panda_leftfinger", "panda_rightfinger"}
LOAD = {"red_block": "roof_on_table_z_N", "green_block": "bridge_on_table_z_N"}
# The published names differ from those used for the initial pilot. Bind only
# that legacy capture, not any other trace with similarly named sources.
PILOT_SUMMARY = "a6e90b72428bb56fb714d2d02ecf885eac016459138f1ddd35e8d3d9df47248b"
PILOT = {
    "run_fallen.py": "d30d6b686b3c11b442cb6a2c6b1b212ec2a539f4c61fe02ca909b02f6c5ac546",
    "fallen_pose.py": "99d936ad6e78c1704443caba97897751ed868952cfb5a0dbce6a41472b09013c",
}


def source_hashes(path):
    lf = path.read_bytes().replace(b"\r\n", b"\n")
    return {hashlib.sha256(b).hexdigest() for b in (lf, lf.replace(b"\n", b"\r\n"))}


def manifest(folder):
    plan = json.loads((folder / "plan.json").read_bytes())
    summary = json.loads((folder / "summary.json").read_bytes())
    check(
        digest(folder / "plan.json") == summary["plan_sha256"]
        and summary["aa"] == 2
        and summary["dt_s"] == 1 / 60
        and summary["task"] == run.reset.paired.TASK,
        "Run configuration",
    )
    check(
        (plan["seed"], plan["families"], plan["step_hz"], plan["camera_hz"], plan["warmup"], plan["hold"])
        == (run.SEED, list(run.FAMILIES), 60, 30, 5, 120),
        "Plan configuration",
    )
    check(
        summary["startup_sha256"] in source_hashes(SIM / "startup.py")
        and summary["geometry_sha256"] in source_hashes(SIM / "success.py"),
        "Changed task geometry or startup",
    )
    sources = dict(plan["source_sha256"])
    modules = [run.reset, run.reset.pilot, run.reset.replay]
    if "run_fallen.py" in sources:
        check(
            digest(folder / "summary.json") == PILOT_SUMMARY
            and all(sources.pop(k, None) == v for k, v in PILOT.items()),
            "Unknown legacy run",
        )
    else:
        modules.extend([run, geo])
    for mod in modules:
        path = Path(mod.__file__)
        check(sources.pop(path.name, None) in source_hashes(path), "Source mismatch " + path.name)
    check(not sources, "Unexpected source")
    expected = list(run.specifications())
    check(len(expected) == len(plan["specs"]) == len(summary["results"]) == 27, "Case count")
    for spec, ref in zip(plan["specs"], expected, strict=True):
        check(
            {k: v for k, v in spec.items() if k != "goals"} == {k: v for k, v in ref.items() if k != "goals"},
            "Different scene or order",
        )
        check(set(spec["goals"]) == set(BLOCKS), "Goal objects")
        for obj in BLOCKS:
            for key, val in ref["goals"][obj].items():
                a = spec["goals"][obj][key]
                check(
                    a == val
                    if isinstance(val, str)
                    else np.shape(a) == np.shape(val) and np.allclose(a, val, rtol=0, atol=1e-10),
                    "Changed reset goal " + key,
                )
    return plan["specs"], summary["results"]


def cameras(directory, data):
    from PIL import Image

    check(set(data) == {"5", "125"}, "Camera steps")
    hashes = []
    for step in (5, 125):
        check(set(data[str(step)]) == {"front", "wrist"}, "Camera names")
        for name, cam in data[str(step)].items():
            file = f"step{step:03d}-{name}.png"
            path = directory / file
            check(
                cam["file"] == file
                and digest(path) == cam["sha256"]
                and cam["frame"] == (step - 5) // 2 + 1
                and cam["time_after_start_s"] == (step - 5) / 60,
                "Missing or shifted camera",
            )
            with Image.open(path) as image:
                check(
                    image.size == (640, 480)
                    and image.mode == "RGB"
                    and image.format == "PNG"
                    and np.ptp(np.asarray(image)) > 0,
                    "Image geometry or flat RGB",
                )
            hashes.append(cam["sha256"])
    return hashes


def check_clocks(case):
    start, zero, samples = case["start"], case["step_zero"], case["samples"]
    check(
        zero["step"] == 0 and all(zero[k] is None for k in ("forces_N", "hand_N", "table_points")),
        "Reset has no physical contact readout",
    )
    check([s["step"] for s in samples] == list(range(1, 126)), "Missing or repeated physics step")
    check(case["snapshots"] == [zero, samples[4], samples[124]], "Changed snapshots")
    q = start["reset"]["joint_pos"]
    check(
        start["warmup_steps"] == 5
        and case["hold_command"] == start["warmup_action"] == q[:7] + [1.0]
        and np.allclose(
            q, [0, np.deg2rad(-34), 0, -3 * np.pi / 4, 0, np.pi / 2, np.pi / 4, 0.04, 0.04], atol=1e-6, rtol=0
        )
        and start["reset"]["joint_vel"] == [0.0] * 9,
        "Changed home or hold",
    )
    for state, tick in ((start["reset"], zero), (start, samples[4])):
        check(state["lighting"] == [5000.0, 5600.0], "Changed lighting")
        for obj in BLOCKS:
            block = tick["blocks"][obj]
            for key, raw in (
                ("root_m", "position"),
                ("linear_velocity_m_s", "lin_vel"),
                ("angular_velocity_rad_s", "ang_vel"),
            ):
                check(block[key] == state["object_" + raw][obj], "Mismatched start " + key)
            check(
                np.allclose(
                    block["quat_wxyz"], run.reset.unit(state["object_quat_wxyz"][obj]), atol=1e-8, rtol=0
                ),
                "Mismatched start rotation",
            )


def check_contacts(sample):
    forces, hand = sample["forces_N"], sample["hand_N"]
    check(
        set(forces) == {*CONTACTS, "roof_bridge_norm_N"} and np.isfinite(list(forces.values())).all(),
        "Missing forces",
    )
    check(set(hand) == HANDS and set(sample["table_points"]) == set(BLOCKS), "Contact probes")
    for row in hand.values():
        values = np.asarray(list(row.values()))
        check(
            set(row) == {"table", *BLOCKS} and np.isfinite(values).all() and (values >= 0).all(), "Hand forces"
        )
    for body in sample["table_points"].values():
        count, sep = body["points"], body["min_separation_mm"]
        check(
            type(count) is int
            and 0 <= count < 64
            and (sep is None if count == 0 else np.isfinite(sep))
            and np.isfinite(body["max_point_force_N"])
            and body["max_point_force_N"] >= 0,
            "Table contacts",
        )


def check_pose(item, goal):
    q = item["quat_wxyz"]
    check(
        np.shape(q) == (4,) and abs(np.linalg.norm(q) - 1) < 1e-6 and np.shape(item["root_m"]) == (3,), "Pose"
    )
    expected = geo.errors(goal, item["root_m"], q)
    for key, name, scale in (
        ("speed_mm_s", "linear_velocity_m_s", 1000),
        ("omega_rad_s", "angular_velocity_rad_s", 1),
    ):
        check(np.shape(item[name]) == (3,) and np.isfinite(item[name]).all(), "Velocity")
        expected[key] = np.linalg.norm(item[name]) * scale
    for key, value in expected.items():
        check(
            np.shape(item[key]) == np.shape(value) and np.allclose(item[key], value, rtol=0, atol=1e-7),
            "Pose readback mismatch " + key,
        )


def observed(samples, obj):
    """One object. The 10-degree diagnostic includes warmup, support excludes it."""
    force = LOAD[obj]
    blocks = [s["blocks"][obj] for s in samples]
    sep = [s["table_points"][obj]["min_separation_mm"] for s in samples[:5] if s["table_points"][obj]["points"]]
    return dict(
        warmup_peak_xy_mm=max(b["xy_error_mm"] for b in blocks[:5]),
        warmup_peak_speed_mm_s=max(b["speed_mm_s"] for b in blocks[:5]),
        warmup_min_gap_mm=min(b["bottom_gap_mm"] for b in blocks[:5]),
        warmup_min_separation_mm=min(sep, default=None),
        warmup_peak_table_N=max(s["forces_N"][force] for s in samples[:5]),
        supported_steps_6_125=sum(s["forces_N"][force] > 0 for s in samples[5:]),
        tilt5_deg=blocks[4]["tilt_deg"],
        tilt125_deg=blocks[124]["tilt_deg"],
        peak_orientation_error_deg=max(b["orientation_error_deg"] for b in blocks),
        first_over_10deg=next(
            (s["step"] for s, b in zip(samples, blocks) if b["orientation_error_deg"] > 10), None
        ),
        final_xy_error_mm=blocks[-1]["xy_error_mm"],
        peak_hand_N=max(h[obj] for s in samples for h in s["hand_N"].values()),
        last30_peak_speed_mm_s=max(b["speed_mm_s"] for b in blocks[-30:]),
    )


def audit_scene(case, spec):
    check(case["spec"] == spec and case["start"]["seed"] == spec["family_seed"], "Changed scene")
    check_clocks(case)
    samples = case["samples"]
    for s in samples:
        check_contacts(s)
    row = dict(case=spec["name"], family=spec["family"], seed=spec["family_seed"], condition=spec["condition"])
    for obj in LOAD:
        goal = spec["goals"][obj]
        initial = case["step_zero"]["blocks"][obj]
        check(
            initial["speed_mm_s"] == 0
            and initial["omega_rad_s"] == 0
            and initial["bottom_gap_mm"] > 0
            and initial["xy_error_mm"] < 0.001
            and initial["orientation_error_deg"] < 0.001,
            "Initial state",
        )
        for s in (case["step_zero"], *samples):
            check_pose(s["blocks"][obj], goal)
        fields = dict(
            mode=goal["mode"],
            x_m=goal["center_m"][0],
            y_m=goal["center_m"][1],
            yaw_deg=goal["yaw_deg"],
            initial_gap_mm=initial["bottom_gap_mm"],
            **observed(samples, obj),
        )
        row.update({obj.split("_")[0] + "_" + key: value for key, value in fields.items()})
    row["peak_hand_table_N"] = max(h["table"] for s in samples for h in s["hand_N"].values())
    row["peak_between_blocks_N"] = max(s["forces_N"]["roof_bridge_norm_N"] for s in samples)
    return row


def verify(folder):
    specs, results = manifest(folder)
    rows, images = [], []
    for spec, result in zip(specs, results, strict=True):
        directory = folder / spec["name"]
        src = directory / "observations.json"
        check(digest(src) == result["sha256"], "Changed trace " + spec["name"])
        case = json.loads(src.read_bytes())
        row = audit_scene(case, spec)
        check(result == run.summarize(spec, case["samples"], result["sha256"]), "Summary mismatch")
        images.extend(cameras(directory, case["cameras"]))
        rows.append(row)
    return rows, images


def csv_report(path, rows):
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: format(v, ".9g") if isinstance(v, float) else v for k, v in row.items()})
    if path.exists():
        check(path.read_text(encoding="utf-8-sig") == text.getvalue(), "Existing CSV differs")
    else:
        with path.open("x", encoding="utf-8", newline="") as file:
            file.write(text.getvalue())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--csv", type=Path, help="Write a new CSV or check an existing one")
    args = parser.parse_args()
    rows, images = verify(args.folder)
    if args.csv:
        csv_report(args.csv, rows)
    crossed = [
        (r["case"], obj, r[obj + "_first_over_10deg"])
        for r in rows
        for obj in ("red", "green")
        if r[obj + "_first_over_10deg"] is not None
    ]
    print(
        json.dumps(
            dict(
                scenes=len(rows),
                physics_steps=125 * len(rows),
                png=len(images),
                objects_supported_120=sum(
                    r[o + "_supported_steps_6_125"] == 120 for r in rows for o in ("red", "green")
                ),
                over10=crossed,
                summary_sha256=digest(args.folder / "summary.json"),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
