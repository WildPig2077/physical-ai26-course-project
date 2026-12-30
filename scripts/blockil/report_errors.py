"""Recompute the BlockIL error table on CPU from three separate LeRobot v3 roots."""

import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from policy import VisualPolicy
from reader import STEPS, decode, source, vectors
from train import run


def samples(folder, expected):
    meta = json.loads((folder / "meta/info.json").read_text(encoding="utf-8-sig"))
    if meta["total_episodes"] != expected:
        raise ValueError(f"Expected {expected} demonstrations")
    items = []
    for i in range(expected):
        a, video, start = source(folder, i)
        if a.shape != (1615, 8) or not np.isfinite(a).all():
            raise ValueError("Incomplete 60 Hz demonstration")
        frames = decode(video, start)
        items.append((a, frames, hashlib.sha256(a.tobytes()).digest()))
    return items


def mae(model, demos):
    """Feed exactly the 12 image observations used by the deployed student."""
    n = len(demos)
    obs = {t: np.stack([frames[t] for _, frames, _ in demos]) for t in STEPS.ravel()}
    empty = np.zeros((n, 480, 640, 3), dtype=np.uint8)
    state = np.zeros((n, 9), dtype=np.float32)
    target = np.stack([d[0] for d in demos], axis=1)
    policy = VisualPolicy(model)
    policy.reset()
    pred = np.stack(
        [policy.infer(state, obs.get(t, empty), empty) for t in range(len(target))]
    )
    np.testing.assert_array_equal(pred[:, :, 7], target[:, :, 7])
    return np.abs(np.rad2deg(pred[:, :, :7] - target[:, :, :7])).mean(
        (0, 2), dtype=np.float64
    )


def score(folder, dev):
    held = samples(dev, 2)
    reserved = {d[2] for d in held}
    previous = set()
    records = []
    for version, n in (("v1", 10), ("v2", 24)):
        demos = samples(folder / ("teacher-" + version), n)
        ids = {d[2] for d in demos}
        if len(reserved) != 2 or len(ids) != n or ids & reserved or not previous <= ids:
            raise ValueError(
                "Duplicated actions or mismatched training and development sets"
            )
        previous = ids
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.npz"
            log = run(
                np.stack([vectors(d[1]) for d in demos]),
                np.stack([d[0] for d in demos]),
                path,
            )
            for split, items in (("train", demos), ("dev", held)):
                errors = mae(path, items)
                for i, error in enumerate(errors):
                    loo = f"{log['arms_mae_deg'][i]:.10f}" if split == "train" else ""
                    records.append((version, split, i, f"{error:.10f}", loo))
        del demos
    return records


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "folder", type=Path, help="Directory containing teacher-v1 and teacher-v2"
    )
    p.add_argument("--dev", type=Path, help="Independent teacher-dev2 directory")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        raise FileExistsError("Choose a new output filename")
    records = score(args.folder, args.dev or args.folder / "teacher-dev2")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("fit", "split", "episode", "mae_deg", "loo_mae_deg"))
        writer.writerows(records)


if __name__ == "__main__":
    main()
