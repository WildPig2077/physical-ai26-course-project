"""Infer historical House Assembly attempt order from the recorded RectLight.

CPU-only diagnostic for a *single uninterrupted batch*. Supply the candidate
collection seed, number of attempts and number of parallel environments. Only
the lighting stream is checked here. It cannot establish whether an unrecorded
attempt failed or independently verify the assumed parallelism.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import struct
from collections.abc import Sequence
from pathlib import Path


def _light_key(values):
    if len(values) != 2 or not all(math.isfinite(v) for v in values):
        raise ValueError("Expected finite light intensity and temperature")
    # The USD attributes and LeRobot columns both store float32.
    return struct.pack("<ff", *values)


def light_sequence(seed: int, attempts: int) -> list[tuple[float, float]]:
    """Replay randomize_light from simulator/utils/domain_randomization.py."""
    rng = random.Random(f"{seed}:rect_light")
    samples = []
    for _ in range(attempts):
        intensity = rng.uniform(4500.0, 5500.0)
        for _ in range(3):
            rng.uniform(0.0, 0.0)  # RGB variation=0 still advances its RNG
        samples.append((intensity, rng.uniform(5300.0, 5900.0)))
    return samples


def infer_order(
    lighting: Sequence[Sequence[float]], *, seed: int, num_envs: int, attempts: int,
) -> list[int]:
    """Return zero-based candidate attempt indices in the supplied order."""
    if (type(seed) is not int or seed < 0 or type(num_envs) is not int or num_envs <= 0
            or type(attempts) is not int or attempts <= 0 or attempts % num_envs):
        raise ValueError("Expected nonnegative seed and a whole number of full rounds")
    lookup = {}
    for index, values in enumerate(light_sequence(seed, attempts)):
        key = _light_key(values)
        if key in lookup:
            raise ValueError("Ambiguous duplicate light samples in candidate sequence")
        lookup[key] = index
    indices = []
    for i, values in enumerate(lighting):
        key = _light_key(values)
        if key not in lookup:
            raise ValueError(f"No exact float32 light match at input row {i} for seed {seed}")
        indices.append(lookup[key])
    if not indices or len(set(indices)) != len(indices):
        raise ValueError("Expected unique observations from a single batch")
    return indices


def _summarize(rows):
    q = [row["j3_rad"] for row in rows]
    if not q:
        return {"n": 0}
    return {
        "n": len(q), "positive_j3": sum(v > 0 for v in q),
        "min_median_max_j3_rad": [min(q), statistics.median(q), max(q)],
        "mean_xy_m": {
            name: [statistics.mean(v) for v in zip(*(row[name] for row in rows))]
            for name in ("green_xy", "red_xy")
        },
    }


def _correlations(rows):
    if len(rows) < 3:
        return {}
    q = [r["j3_rad"] for r in rows]
    fields = {"slot": [r["slot"] for r in rows]}
    for block in ("green", "red"):
        for j, axis in enumerate("xy"):
            fields[block + "_" + axis] = [r[block + "_xy"][j] for r in rows]
    return {
        k: statistics.correlation(q, values) if min(q) != max(q) and min(values) != max(values) else None
        for k, values in fields.items()
    }


def audit_batch(dataset: Path, *, seed: int, num_envs: int, attempts: int) -> dict:
    import pyarrow.parquet as pq

    columns = ["episode_index", "frame_index", "lighting.rect_light", "observation.state",
               "object_position.green_block", "object_position.red_block"]
    rows = []
    for path in sorted((dataset / "data").rglob("*.parquet")):
        rows.extend(pq.read_table(path, columns=columns, filters=[("frame_index", "=", 0)]).to_pylist())
    rows.sort(key=lambda r: r["episode_index"])
    count = json.loads((dataset / "meta/info.json").read_text(encoding="utf-8"))["total_episodes"]
    if [r["episode_index"] for r in rows] != list(range(count)):
        raise ValueError("Missing or duplicate first frame in batch")
    order = infer_order([r["lighting.rect_light"] for r in rows], seed=seed, num_envs=num_envs, attempts=attempts)
    if order != sorted(order):
        raise ValueError("Observed episode order differs from the candidate light stream")
    saved = [
        {
            "episode_index": row["episode_index"], "attempt_index": i,
            "round": i // num_envs, "slot": i % num_envs,
            "j3_rad": row["observation.state"][2],
            "green_xy": row["object_position.green_block"][:2],
            "red_xy": row["object_position.red_block"][:2],
            "lighting": row["lighting.rect_light"],
        }
        for i, row in zip(order, rows, strict=True)
    ]
    matched = set(order)
    groups = [[r for r in saved if r["slot"] == slot] for slot in range(num_envs)]
    return {
        "dataset": dataset.name, "candidate_seed": seed, "assumed_envs": num_envs,
        "assumed_attempts": attempts, "matched": len(order), "index_base": 0,
        "method": "Exact float32 RectLight sequence. Slots assume full rounds in increasing env order.",
        "limits": "Frame 0 joint state precedes its action. Object roots follow it. Missing attempts have unknown outcome.",
        "unmatched_attempt_indices": sorted(set(range(attempts)) - matched),
        "by_slot": [_summarize(group) for group in groups],
        "pearson_r_j3": _correlations(saved),
        "pearson_r_j3_by_slot": [_correlations(group) for group in groups],
        "episodes": saved,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--num-envs", type=int, required=True)
    parser.add_argument("--attempts", type=int, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = audit_batch(args.dataset, seed=args.seed, num_envs=args.num_envs, attempts=args.attempts)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write(chr(10))
    print(json.dumps({k: v for k, v in report.items() if k != "episodes"}, indent=2))


if __name__ == "__main__":
    main()
