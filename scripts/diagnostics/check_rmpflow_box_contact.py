"""Recheck the two V3 cohorts in rmpflow-box-displacement.csv without Isaac Sim."""

import argparse
import csv
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy.spatial.transform import Rotation

REFERENCE = Path(__file__).resolve().parents[2] / "docs/entry-level/rmpflow-box-displacement.csv"
# Open intervals in the box root frame, metres. See eval/toy_blocks_collection_eval.py.
LOW = np.array([-0.1425, -0.0959, 0.0])
HIGH = np.array([0.1332, 0.0932, 0.11])


def block_flags(obj, rotation):
    delta = obj[:, :3, :3] - obj[:, 3:4, :3]
    local = np.einsum("tij,tkj->tki", rotation.inv().as_matrix(), delta)
    return ((local > LOW) & (local < HIGH)).all(axis=2)


def measure(data):
    """Use recorded positions and forces. All indices here are zero-based post-step samples."""
    obj, phase, index = data["obj"], data["phase"], data["index"]
    box = obj[:, 3, :3]
    rotation = Rotation.from_quat(np.roll(obj[:, 3, 3:], -1, axis=1))  # wxyz -> xyzw
    inside = block_flags(obj, rotation)
    success = inside.all(axis=1)
    mismatch = np.flatnonzero(success != data["success"])
    if mismatch.size:
        raise ValueError(f"Recorded success disagrees at step {mismatch[0] + 1}")

    names = data["body_names"].tolist()
    fingers = [names.index("panda_leftfinger"), names.index("panda_rightfinger")]
    forces = np.linalg.norm(data["pf"], axis=-1)  # step, arm link, object
    contacts = forces[:, :, 3] > 0
    hits = np.flatnonzero(contacts.any(axis=1))
    if not hits.size or hits[0] == 0 or hits[0] + 59 >= len(box):
        raise ValueError("Need the step before first contact and 60 steps starting at contact")
    hit = hits[0]
    dist = np.linalg.norm(box[:, :2] - box[hit - 1, :2], axis=1) * 1000
    yaw = (rotation[hit:] * rotation[hit - 1].inv()).as_euler("zyx", degrees=True)[:, 0]

    def before(block, stage):
        steps = np.flatnonzero((index == block) & (phase == stage))
        if not steps.size or steps[0] == 0:
            raise ValueError(f"Missing reference before block {block} {stage}")
        return steps[0] - 1

    green_pick = before(0, "close")
    green_carry = (index == 0) & (phase == "place")
    red_carry, release = before(2, "place"), before(2, "open")
    targets = box[[hit - 1, red_carry]] + [0.0, -0.074, 0.265]
    xy = rotation[release].inv().apply(targets - box[release])[:, :2]
    old, updated = np.minimum(xy - LOW[:2], HIGH[:2] - xy).min(axis=1) * 1000
    error = data["goal"][green_pick, :3] - data["hand"][green_pick, :3]
    finger_box = forces[:, fingers, 3]
    finger_green = forces[:, fingers, 0]
    summary = dict(
        seed=int(data["seed"]), steps=len(box), hit_step=hit + 1, arm_box_steps=len(hits),
        after_30_mm=dist[hit + 29], after_60_mm=dist[hit + 59], pre_green_close_mm=dist[green_pick],
        peak_mm=dist[hit:].max(), red_carry_start_mm=dist[red_carry], end_mm=dist[-1],
        peak_abs_yaw_deg=np.abs(yaw).max(), green_pick_error_mm=np.linalg.norm(error) * 1000,
        green_phase_dual_box_steps=(finger_box[green_carry] > 0.1).all(axis=1).sum(),
        green_phase_dual_green_steps=(finger_green[green_carry] > 0).all(axis=1).sum(),
        blue_in_before_hit=int(inside[hit - 1, 1]), blue_last60=int(inside[-60:, 1].all()),
        green_last60=int(inside[-60:, 0].all()), red_last60=int(inside[-60:, 2].all()),
        red_old_margin_mm=old, red_updated_margin_mm=updated,
    )
    links = ["|".join(names[i] for i in np.flatnonzero(mask)) for mask in contacts]
    trace = dict(
        step=range(1, len(box) + 1), phase=phase, block_index=index, box_contact_links=links,
        max_link_box_N=forces[:, :, 3].max(axis=1), left_box_N=finger_box[:, 0], right_box_N=finger_box[:, 1],
        left_green_N=finger_green[:, 0], right_green_N=finger_green[:, 1], box_shift_mm=dist,
        green_in=inside[:, 0], blue_in=inside[:, 1], red_in=inside[:, 2],
        success=success, recorded_success=data["success"],
    )
    return summary, trace


def verify(archive, row):
    source = row["source"]
    raw = archive.read(source)
    if hashlib.sha256(raw).hexdigest() != row["sha256"]:
        raise ValueError(f"{source}: SHA-256 mismatch")
    with np.load(io.BytesIO(raw), allow_pickle=False) as data:
        summary, trace = measure(data)
    for key, value in summary.items():
        # The reference CSV rounds continuous measurements to five decimal places.
        if not np.isclose(value, float(row[key]), atol=0.000005001, rtol=0):
            raise ValueError(f"{source}: {key} measured {value}, expected {row[key]}")
    return summary, trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="New directory for per-step and per-run CSVs")
    args = parser.parse_args()
    with REFERENCE.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    args.out.mkdir(parents=True, exist_ok=False)
    measured = []
    with ZipFile(args.archive) as archive, (args.out / "steps.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        for row in rows:
            summary, trace = verify(archive, row)
            if not measured:
                writer.writerow(["source", *trace])
            writer.writerows((row["source"], *step) for step in zip(*trace.values(), strict=True))
            measured.append({**row, **summary})
    with (args.out / "episodes.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(measured)
    for cohort in ("pr37", "earlier"):
        group = [r for r in measured if r["cohort"] == cohort]
        old = sum(r["red_old_margin_mm"] > 0 for r in group)
        updated = sum(r["red_updated_margin_mm"] > 0 for r in group)
        print(f"{cohort}: verified {len(group)} runs, {sum(r['steps'] for r in group)} steps, "
              f"positive red target margin {old}/{len(group)} -> {updated}/{len(group)}")


if __name__ == "__main__":
    main()
