"""Strict paired audit of 36 additional upright D development cases.

Run from the checkout with --root, --model-dir and --out. The nine directories
are adgt/adrgb/adedge, cdgt/cdrgb/cdedge and bdgt/bdrgb/bdedge. The seed and
case index together identify a design. Each triple is checked independently.
The original cloud summaries carry no device name. The public launcher records
a device name, which identifies the model of GPU, not an individual GPU.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.diagnostics import house_xy_yaw_audit as audit
from scripts.diagnostics import house_xy_yaw_rollout as run

require = audit.require
GROUPS = (("a", 9318), ("c", 9319), ("b", 9320))
MODES = (("gt", "gt"), ("rgb", "rgb"), ("contour", "edge"))
INDICES = tuple(range(3, 48, 4))

# Each original launcher changed its seed literal only. GT and RGB used the
# first digest. The visible-boundary RGB launcher used the second.
LAUNCHERS = {
    9318: ("b13fa5a936517fc50a8675015e1f844a02f86f41b024a8d516e5128da9de62a1",
           "a1928f29cee71ce0f05a8c6f8d7f5b3d020edd1e8e67b84642f42bb350fad390"),
    9319: ("84cf1e6590852e53ed98e64af34b96b15f46578236f0d0ffe667215fe196bdd1",
           "3e14514e54b5641fb8bea1faf93d34fd400bb11e7fcb05ce669fa1ca79915039"),
    9320: ("3e25d677a31c08df5369f7910dad9a6a3dfc86f6393654a4e1c8ce7296765356",
           "233ce03f79373b5111d1d954b690db64c18467d6166819a5defefc20f3d9f889"),
}


def check_header(data, seed, mode):
    require(mode in ("gt", "rgb", "contour"), "unknown mode")
    require(seed in LAUNCHERS and type(data["seed"]) is int and data["seed"] == seed, "wrong pilot seed")
    require(data["indices"] == list(INDICES) and data["complete"] is True
            and data["rankable"] is False and len(data["episodes"]) == 12, "incomplete D batch")
    for i, row in zip(INDICES, data["episodes"], strict=True):
        require(row["episode"] == i and row["variant"] == "D", "wrong D index or variant")
    legacy = "run_yaw.py" in data["source_sha256"]
    contour = legacy and mode == "contour"
    require(data["mode"] == ("rgb" if contour else mode)
            and data.get("estimator") == ("visible" if contour else None), "wrong estimator")
    expected = LAUNCHERS[seed][int(mode == "contour")]
    if legacy:
        require(data["source_sha256"]["run_yaw.py"] == expected, "wrong seed launcher")
    core = audit._sources(data["source_sha256"], mode, expected)
    device = "" if legacy else data.get("device_name")
    require(legacy or (isinstance(device, str) and device.strip()), "missing device name")
    return core, device


def verify_group(root, model, group, seed):
    require((group, seed) in GROUPS, "wrong seed group")
    cases = list(run.reset.cases(seed))[:48]
    batches, hashes, devices, summaries = [], [], [], {}
    for mode, suffix in MODES:
        folder = root / f"{group}d{suffix}"
        raw = (folder/"summary.json").read_bytes()
        data = json.loads(raw)
        core, device = check_header(data, seed, mode)
        hashes.append(core)
        devices.append(device)
        summaries[mode] = run.evidence.sha256(raw)
        batches.append(audit._read_run(mode, folder, model, data, False, seed, cases, list(INDICES)))
    require(hashes[0] == hashes[1] == hashes[2], "different program versions")
    require(devices[0] == devices[1] == devices[2], "mismatched device names")
    records = audit.merge(*batches)
    require(len(records) == 36 and all(r["paired_design"] for r in records), "unpaired D results")
    rows = []
    for row in records:
        i = row["index"]
        family = cases[i][0]
        rows.append(dict(pilot_seed=seed, group=group.upper(), family_seed=family["family_seed"],
                         design_id=f"{seed}-{i:02d}", device_name=devices[0],
                         device_verified=int(bool(devices[0])), summary_sha256=summaries[row["mode"]], **row))
    return rows, hashes[0]


def audit_all(root, model_dir):
    weight = model_dir/"model.npz"
    require(run.replay.digest(weight) == run.FROZEN[4][0], "checkpoint digest")
    model = run.student.VisualIL(weight, expected_version=4).model
    return verify_study(root, model)


def verify_study(root, model):
    rows, sources = [], []
    for group, seed in GROUPS:
        batch, core = verify_group(root, model, group, seed)
        rows.extend(batch)
        sources.append(core)
    require(sources[0] == sources[1] == sources[2], "different program versions across seeds")
    original = {audit.CASES[i][0]["family_seed"] for i in INDICES}
    families = {r["family_seed"] for r in rows}
    require(len(rows) == 108 and len(families) == 36 and families.isdisjoint(original),
            "expected 36 new development families")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--model-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    require(not args.out.exists(), "specify a new CSV")
    rows = audit_all(args.root, args.model_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("development families", 36, "rows", len(rows), "successes",
          {m:sum(r["success"] for r in rows if r["mode"] == m) for m, _ in MODES},
          "CSV SHA256", run.replay.digest(args.out))


if __name__ == "__main__":
    main()
