"""Replay only the frozen observer on authenticated development archives.

One row per original single-gate push. These runs mix different controllers
and repeat scenes. They are not independent trials or a policy comparison.
Each pinned trial binds the exact historical source manifest and case order.
The observer receives only RGB, fixed calibration and a fresh fit from RGB0.
Outcome, force and motion columns are attached afterward for analysis only.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image
from scripts.diagnostics.house_righting import audit, roof_observer as observer, vision

OBSERVER = "e4c6b53e5d8c55bfdc611b599f5f2b39f685351d91c24f6e49d202dd706e6b11"
# SHA-256 of the original trial.json files. d2 is a separate nine-case run.
TRIALS = {
    "db18": "68e9e667d9037eddf0bdb9ab184a436fa00e968df2f7cd3c4373ebfe4e4d0d80",
    "dr18": "17b4c40339a1e02839446c587bb9c32e73e532575283efa020b8595c6ef16baa",
    "df18": "ccd79e76d06fdb1d096ae779324b315fc743812eb0489e6abcddbd1a1d328b1d",
    "b21": "ec363ed812c7b4a9480de2b7cda33b3fd7da95e5a19b60052938660c6fd3e757",
    "r21": "1c9729815624d9748e03320bc04d8de287fc6774a38f9ee28b473ec0d78d5ba7",
    "o21": "45221a57de21114fa10fb900058b38ed58054563172f6efa317d44f903d5f02f",
    "f21": "cce98b81146dca231b0553b89395ebce92df974f2e90d1abe9159deb6ab0c226",
    "d2": "0301ef870ef9413aa6ca0d6d5c213f07b59e9c2b62db38b8b8254a65c420eb97",
    "db22": "b85ffb7a108f6d7d0f072da10a632ae409220e1302cfb0e2f8e19f8cc6ac3363",
    "dr22": "ea370bba9f07d22b33613b660b976f90f8c5f08d47b9dfcc594256df7f6372d3",
    "df22": "a5aa33a6f35a07155f5808f9e0dfd45c9961a6bae74765872479106c93dd36a0",
    "db23": "2180f6f7ec1d8a6c9f171cff5bc3d3f6ef93bec7b31863239852e82c064429a3",
    "df23": "8bb446cf03856d6d64757023533093b7a67114a117d425af8718e16159e4dd9a",
}
FRESH = {"db23", "df23"}
STEPS = (236, 270)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def observe(folder, row, camera):
    cal = {k: camera[k] for k in ("pos_m", "quat_wxyz", "intrinsics")}
    values = {}
    for step in (0, *STEPS):
        key = f"step{step:04d}-front"
        with Image.open(folder / (key + ".png")) as im:
            rgb = np.asarray(im.convert("RGB"))
        digest = sha(rgb.tobytes())
        audit.require(digest == row["frame_sha256"][key], "changed front RGB")
        values[f"rgb{step}_sha256"] = digest
        if step == 0:
            initial = vision.estimate(rgb, **cal)
            start = {k: initial[k] for k in ("red_xy", "red_yaw_deg", "roll_deg")}
            for k, value in start.items():
                audit.same(value, row["input"][k], "initial RGB estimate", 1e-6)
            continue
        fit = observer.estimate_turn(rgb, **cal, **start)
        angle = fit["turn_deg"]
        values[f"below{step}"] = int(angle < observer.BALANCE_DEG) if fit["observed"] else None
        for k in ("reason", "turn_deg", "mean_edge_error_px", "low_deg", "high_deg"):
            values[f"{k}_{step}"] = fit[k]
    return values


def measure(folder, row):
    for name in ("trace", "reset"):
        file = folder / ("trace.npz" if name == "trace" else "reset.json")
        audit.require(sha(file.read_bytes()) == row[name + "_sha256"], "changed " + name)
    scene = audit.load(folder / "reset.json")
    values = observe(folder, row, scene["cameras"]["front"])
    with np.load(folder / "trace.npz", allow_pickle=False) as data:
        t = dict(data)
    audit.check_samples(t, row, scene)
    audit.righted(row, t)  # Check original 411..440 load, tilt, speed and finger labels.
    gate = row["gate"]["step"]
    active = row["plan"]["active"]
    audit.require(active in ("left", "right") and 174 <= gate <= 192, "unexpected push")
    force = t["contacts"][:441, 3 if active == "left" else 4]
    hits = np.flatnonzero(force > 0)
    for step in STEPS:
        values[f"actual_turn_deg_{step}"] = round(90. - float(t["red_tilt_deg"][step]), 5)
    values.update(righted=int(row["righting"]["passed"]), gate_step=gate,
                  push_end=gate + 72, tip270_mm=round(float(t["measured_finger_mm"][270, 0]), 4),
                  force270_N=round(float(force[270]), 6),
                  last_force_step=int(hits[-1]) if len(hits) else None,
                  trace_sha256=row["trace_sha256"])
    return values


def collect(root, split):
    output, skipped = [], Counter()
    for code, digest in TRIALS.items():
        if (code in FRESH) != (split == "9323"):
            continue
        path = root / code
        protocol = audit.load(path / "trial.json")
        summary = audit.load(path / "summary.json")
        audit.require(sha((path / "trial.json").read_bytes()) == summary["protocol_sha256"] == digest
                      and protocol["indices"] == summary["indices"] ==
                      [r["index"] for r in summary["episodes"]], "archive mismatch " + code)
        for row in summary["episodes"]:
            folder = path / f"ep{row['index']:03d}"
            audit.require(row == audit.load(folder / "summary.json"), "episode mismatch")
            if row.get("reposition", {}).get("started"):
                skipped["reposition"] += 1
                continue
            audit.require(row["push_started"] == row["gate"].get("passed", False), "gate mismatch")
            if not row["push_started"]:
                skipped["no_push"] += 1
                continue
            output.append(dict(batch=code, seed=protocol["seed"], case=row["index"],
                               runner_sha256=protocol["source_sha256"]["rollout.py"],
                               **measure(folder, row)))
    expected = (237, 9, 3) if split == "original" else (43, 5, 0)
    audit.require((len(output), skipped["no_push"], skipped["reposition"]) == expected,
                  "unexpected denominator")
    print(split, len(output), dict(skipped))
    for step in STEPS:
        counts = Counter()
        errors = []
        for r in output:
            flag = r[f"below{step}"]
            if flag is None:
                counts["missing"] += 1
                continue
            counts[("FP" if r["righted"] else "TP") if flag else
                   ("TN" if r["righted"] else "FN")] += 1
            errors.append(abs(r[f"turn_deg_{step}"] - r[f"actual_turn_deg_{step}"]))
        print(step, dict(counts), "error deg P50/P95/max",
              np.percentile(errors, [50, 95, 100]) if errors else None)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--split", choices=("original", "9323"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = Path(observer.__file__).read_bytes().replace(b"\r\n", b"\n")
    audit.require(sha(source) == OBSERVER, "not the frozen observer")
    rows = collect(args.root, args.split)
    with args.out.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
