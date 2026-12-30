"""CPU-only paired VisualIL refits for the two fixed House Assembly coverage subsets."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

import house_visual_il as policy


DOCS = Path(__file__).resolve().parents[2] / "docs"
FRONT = "videos/observation.images.front/chunk-000/file-000.mp4"
PARQUET = "data/chunk-000/file-000.parquet"
FRONT_SHA = {
    "house_assembly_iter1": "e2eda358928784af6bc7058280ead7f4c797067b0a0f758f62a185c0c5297f7b",
    "house_assembly_batch08_20261230": "1b86451781d3d26a2f7d100e420f4d4b2673893d25df0040e711685a80153de9",
}


def read_dataset(folder, expected, count):
    uv, actions, hashes = policy.read_demonstrations(folder)
    if hashes[PARQUET] != expected or hashes[FRONT] != FRONT_SHA[folder.name]:
        raise ValueError(f"Wrong demonstration source: {folder.name}")
    if actions.shape != (count, 775, 8):
        raise ValueError("Unexpected episode count or length")
    # Only use ground truth for coverage and duplicate checks. Never pass it to fit.
    columns = ["object_position.green_block", "object_position.red_block"]
    table = pq.read_table(folder / PARQUET, columns=columns).take(np.arange(count) * 775)
    roots = np.stack([np.asarray(table[k].to_pylist())[:, :2] for k in columns], axis=1)
    return uv, actions, roots


def grids(roots):
    """Row-major indices in the two report specs, including each outer upper edge."""
    def cell(xy, limits):
        x, y = xy.T
        x0, x1, y0, y1 = limits
        if not np.all((x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)):
            raise ValueError("Unexpected position outside the specified grid")
        col = np.searchsorted(np.linspace(x0, x1, 5)[1:-1], x, side="right")
        return col + 4 * (y >= (y0 + y1) / 2)

    green, red = roots[:, 0], roots[:, 1]
    absolute = (3.22, 3.50, 0.78, 0.94)
    return cell(green, absolute), cell(red, absolute), cell(red - green, (-0.24, 0.24, -0.16, 0.16))


def event_errors(model, uv, actions):
    """Distance to the teacher's commanded horizontal hand position before IK."""
    events = model["events"]
    np.testing.assert_array_equal(events, [215, 640])
    targets, _ = policy.forward(actions[:, events, :7])
    anchors = policy.map_pixels(uv, model["beta"])
    predicted = model["mean_p"][events, :2] + model["gains"][events] @ (anchors - model["xy0"])
    errors = np.linalg.norm(predicted - targets[..., :2], axis=-1) * 1000
    # Check event ordering and arithmetic against the metric used by the training script.
    reference = policy.losses(uv, actions, model)
    np.testing.assert_allclose(errors.mean(axis=0), [reference["close_mean_mm"], reference["release_mean_mm"]])
    return errors


def compare(root):
    report = json.loads((DOCS / "report/assets/measurements.json").read_text(encoding="utf8"))
    uv, actions, roots = read_dataset(root / "house_assembly_iter1", report["parquet"], 55)
    other = read_dataset(root / "house_assembly_batch08_20261230", report["parquet7"], 7)
    spec = report["subsets"]
    empty, filled = spec["A"], spec["B"]
    shared = sorted(set(empty) & set(filled))
    union = sorted(set(empty) | set(filled))
    omitted = sorted(set(range(55)) - set(union))
    if (len(empty), len(filled), len(shared), len(union)) != (44, 44, 38, 50) or omitted != [0, 9, 13, 25, 31]:
        raise ValueError("The original paired split changed")
    for i, subset in enumerate((empty, filled)):
        for cells, counts in zip(grids(roots[subset]), (spec["green"], spec["red"], spec["relative_counts"][i])):
            np.testing.assert_array_equal(np.bincount(cells, minlength=8), counts)
    np.testing.assert_array_equal(grids(roots[omitted])[2], [6] * 5)

    models = {}
    for name, ids in (("common", shared), ("empty", empty), ("filled", filled)):
        # No full-data checkpoint, normalization or fitted trajectory is shared.
        models[name] = policy.fit(uv[ids], actions[ids], version=4)
        relative = np.bincount(grids(roots[ids])[2], minlength=8)
        print(name, len(ids), "episodes, relative counts", relative.tolist())

    results = []
    for split, ids, (pixels, commands, starts) in (
        ("omitted5", omitted, (uv[omitted], actions[omitted], roots[omitted])),
        ("rebuild7", range(7), other),
    ):
        distances = np.linalg.norm(starts[:, None] - roots[union], axis=-1).max(axis=-1) * 1000
        if distances.min() <= 10:
            raise ValueError("Both objects are within 10 mm of the same training layout")
        print(split, "minimum distance to training union (mm)", round(distances.min(), 3))
        within = np.linalg.norm(starts[:, None] - starts, axis=-1).max(axis=-1) * 1000
        for i, j in zip(*np.where(np.triu(within <= 10, k=1))):
            print("Nearby evaluation pair", ids[i], ids[j], "distance (mm)", round(within[i, j], 3))
        errors = {name: event_errors(model, pixels, commands) for name, model in models.items()}
        for name, values in errors.items():
            print(name, "close/release mean (mm)", values.mean(axis=0).round(6).tolist())
        delta = errors["filled"] - errors["empty"]
        # Sensitivity to omitting one validation case. No change to either fit.
        reduced = (delta.sum(axis=0) - delta) / (len(delta) - 1)
        print("Lower error counts", (delta < 0).sum(axis=0).tolist())
        print("Omit-one delta bounds (mm)", reduced.min(axis=0).round(6), reduced.max(axis=0).round(6))
        for i, (episode, cell) in enumerate(zip(ids, grids(starts)[2])):
            row = dict(split=split, episode=episode, relative_cell=cell)
            for name, values in errors.items():
                row[f"{name}_close_mm"], row[f"{name}_release_mm"] = (f"{v:.6f}" for v in values[i])
            results.append(row)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--advanced", type=Path, required=True, help="Downloaded project-data/advanced folder")
    parser.add_argument("--out", type=Path, required=True, help="New CSV file")
    args = parser.parse_args()
    results = compare(args.advanced)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=results[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
