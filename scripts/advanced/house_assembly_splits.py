"""Deterministic split generator and leakage auditor for Advanced Level House Assembly.

Generates frozen paired evaluation suites (``dev_cases.json`` = 20 cases,
``heldout_cases.json`` = 30 cases) with four sampling categories, then audits
LeRobot episode starts against near-duplicate leakage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path

import pyarrow.parquet as pq

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced.house_assembly_evidence import read_cases

DEFAULT_OUT_DIR = Path("docs/advanced-level/splits")
MIN_PAIR_DIST_M = 0.105  # strictly above 0.10 m spawn clearance
LEAKAGE_TOL_M = 0.010  # 10 mm max per-object XY distance threshold


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _max_obj_dist(c1: dict, c2: dict) -> float:
    dg = _dist(tuple(c1["green_xy"]), tuple(c2["green_xy"]))
    dr = _dist(tuple(c1["red_xy"]), tuple(c2["red_xy"]))
    return max(dg, dr)


def _sample_category(
    rng: random.Random,
    category: str,
    count: int,
    prefix: str,
    existing: list[dict],
) -> list[dict]:
    cases: list[dict] = []
    attempts = 0
    while len(cases) < count:
        attempts += 1
        if attempts > 50_000:
            raise RuntimeError(f"Could not sample {count} cases for category '{category}'")

        if category == "in_dist_right":
            # Red to the right of green (dx in [0.105, 0.235] m).
            gx = rng.uniform(3.21, 3.35)
            gy = rng.uniform(0.79, 0.93)
            rx = rng.uniform(max(3.32, gx + 0.105), min(3.51, gx + 0.235))
            ry = rng.uniform(0.79, 0.93)
        elif category == "gap_closure_left":
            # Red to the left of green (dx in [-0.235, -0.105] m).
            gx = rng.uniform(3.36, 3.51)
            gy = rng.uniform(0.79, 0.93)
            rx = rng.uniform(max(3.21, gx - 0.235), min(3.40, gx - 0.105))
            ry = rng.uniform(0.79, 0.93)
        elif category == "diagonal_combo":
            # Cross-row diagonal relative offsets (|dy| >= 0.05 m).
            gx = rng.uniform(3.22, 3.50)
            gy = rng.uniform(0.79, 0.84) if (len(cases) % 2 == 0) else rng.uniform(0.88, 0.93)
            ry = rng.uniform(0.89, 0.93) if gy < 0.86 else rng.uniform(0.79, 0.83)
            rx = rng.uniform(3.22, 3.50)
        elif category == "out_of_bounds":
            # Outside [3.20, 3.52] x [0.78, 0.94] by 0.5-3 cm along X or Y.
            side = len(cases) % 4
            if side == 0:
                gx, gy = rng.uniform(3.17, 3.195), rng.uniform(0.79, 0.93)
                rx, ry = rng.uniform(3.32, 3.48), rng.uniform(0.79, 0.93)
            elif side == 1:
                gx, gy = rng.uniform(3.24, 3.40), rng.uniform(0.79, 0.93)
                rx, ry = rng.uniform(3.525, 3.55), rng.uniform(0.79, 0.93)
            elif side == 2:
                gx, gy = rng.uniform(3.24, 3.36), rng.uniform(0.75, 0.775)
                rx, ry = rng.uniform(3.40, 3.50), rng.uniform(0.82, 0.92)
            else:
                gx, gy = rng.uniform(3.24, 3.36), rng.uniform(0.80, 0.90)
                rx, ry = rng.uniform(3.40, 3.50), rng.uniform(0.945, 0.97)
        else:
            raise ValueError(f"Unknown category: {category}")

        gxy = (round(gx, 4), round(gy, 4))
        rxy = (round(rx, 4), round(ry, 4))
        if _dist(gxy, rxy) < MIN_PAIR_DIST_M:
            continue
        if category != "out_of_bounds":
            dx, dy = rxy[0] - gxy[0], rxy[1] - gxy[1]
            if not (-0.24 <= dx <= 0.24 and -0.16 <= dy <= 0.16):
                continue

        candidate = {
            "case_id": f"{prefix}_{len(cases):02d}",
            "category": category,
            "green_xy": [gxy[0], gxy[1]],
            "red_xy": [rxy[0], rxy[1]],
            "delta_xy": [round(rxy[0] - gxy[0], 4), round(rxy[1] - gxy[1], 4)],
            "lighting": [5000.0, 5600.0],
            "instruction": "pick up the triangle and stack it on top of the bridge.",
        }
        if any(_max_obj_dist(candidate, prev) <= LEAKAGE_TOL_M * 1.5 for prev in (*existing, *cases)):
            continue
        cases.append(candidate)
    return cases


def _write_new(path: Path, payload: dict) -> None:
    # Preserve the historical CRLF bytes used by the frozen SHA-256 manifest.
    with path.open("x", encoding="utf-8", newline="\r\n") as stream:
        stream.write(json.dumps(payload, indent=2) + "\n")


def generate_splits(out_dir: Path, seed: int = 20261229) -> dict[str, Path]:
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("Invalid split seed")
    paths = {name: out_dir / name for name in ("dev_cases.json", "heldout_cases.json", "sha256.json")}
    for path in paths.values():
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Refusing to overwrite {path}. Choose a new --out-dir")
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    dev_spec = [("in_dist_right", 6), ("gap_closure_left", 6), ("diagonal_combo", 4), ("out_of_bounds", 4)]
    held_spec = [("in_dist_right", 9), ("gap_closure_left", 9), ("diagonal_combo", 6), ("out_of_bounds", 6)]

    all_cases: list[dict] = []
    dev_cases: list[dict] = []
    for cat, n in dev_spec:
        batch = _sample_category(rng, cat, n, f"dev_{cat}", all_cases)
        dev_cases.extend(batch)
        all_cases.extend(batch)

    held_cases: list[dict] = []
    for cat, n in held_spec:
        batch = _sample_category(rng, cat, n, f"held_{cat}", all_cases)
        held_cases.extend(batch)
        all_cases.extend(batch)

    for name, items in (("dev_cases.json", dev_cases), ("heldout_cases.json", held_cases)):
        payload = {
            "task_id": "Advanced-HouseAssembly-Eval-v0",
            "seed": seed,
            "leakage_tolerance_m": LEAKAGE_TOL_M,
            "count": len(items),
            "cases": items,
        }
        _write_new(paths[name], payload)

    manifest = {
        name: hashlib.sha256(p.read_bytes()).hexdigest()
        for name, p in paths.items() if name != "sha256.json"
    }
    _write_new(paths["sha256.json"], manifest)
    return paths


def audit_dataset_leakage(dataset_root: Path, split_files: list[Path], tol_m: float = LEAKAGE_TOL_M) -> list[dict]:
    """Return every (episode_index, split_file, case_id, max_xy_dist_m) within ``tol_m``."""
    leaks, _ = _audit_dataset(dataset_root, split_files, tol_m)
    return leaks


def _episode_starts(dataset_root: Path) -> dict[int, dict]:
    """Collect one measured first frame per episode, including across shard boundaries."""
    episodes: set[int] = set()
    starts: dict[int, dict] = {}
    frames = 0
    columns = ["episode_index", "frame_index", "object_position.green_block", "object_position.red_block"]
    for parquet in sorted((dataset_root / "data").rglob("*.parquet")):
        with pq.ParquetFile(parquet) as source:
            if not set(columns).issubset(source.schema_arrow.names):
                raise ValueError(f"Missing required audit columns in {parquet}")
            for batch in source.iter_batches(columns=columns):
                frames += batch.num_rows
                for idx, (ep, fr) in enumerate(zip(batch["episode_index"].to_pylist(),
                                                   batch["frame_index"].to_pylist(), strict=True)):
                    if type(ep) is not int or type(fr) is not int or min(ep, fr) < 0:
                        raise ValueError(f"Invalid episode or frame index in {parquet}")
                    episodes.add(ep)
                    if fr != 0:
                        continue
                    if ep in starts:
                        raise ValueError(f"Duplicate frame 0 for episode {ep}")
                    ep_rec = {}
                    for color in ("green", "red"):
                        pos = batch[f"object_position.{color}_block"][idx].as_py()
                        if not isinstance(pos, list) or len(pos) < 2 or not all(
                            type(v) in (int, float) and math.isfinite(v) for v in pos[:2]
                        ):
                            raise ValueError(f"Invalid {color} XY for episode {ep}")
                        ep_rec[f"{color}_xy"] = pos[:2]
                    starts[ep] = ep_rec
    if not episodes:
        raise ValueError(f"No episode rows under {dataset_root / 'data'}")
    if episodes != starts.keys():
        raise ValueError(f"Missing frame 0 for episode {min(episodes - starts.keys())}")
    info = dataset_root / "meta" / "info.json"
    if info.is_file():
        meta = json.loads(info.read_bytes())
        if not isinstance(meta, dict):
            raise ValueError("Invalid dataset metadata")
        for key, actual in (("total_episodes", len(episodes)), ("total_frames", frames)):
            if key in meta and (type(meta[key]) is not int or meta[key] != actual):
                raise ValueError(f"{key} does not match the audited dataset")
    return starts


def _audit_dataset(dataset_root: Path, split_files: list[Path], tol_m: float) -> tuple[list[dict], int]:
    if not math.isfinite(tol_m) or tol_m < 0:
        raise ValueError("Tolerance must be finite and non-negative")
    if not split_files:
        raise ValueError("Provide at least one split file")
    split_cases: list[tuple[str, dict]] = []
    for sf in split_files:
        cases, _ = read_cases(sf)
        split_cases.extend((sf.name, case) for case in cases)

    starts = _episode_starts(dataset_root)
    leaks: list[dict] = []
    for ep, ep_rec in starts.items():
        for sname, case in split_cases:
            d = _max_obj_dist(ep_rec, case)
            if d <= tol_m:
                leaks.append({"episode_index": ep, "split": sname, "case_id": case["case_id"],
                              "max_xy_dist_m": round(d, 5)})
    return leaks, len(starts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate or audit House Assembly evaluation splits.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    gen.add_argument("--seed", type=int, default=20261229)

    aud = sub.add_parser("audit")
    aud.add_argument("--dataset", type=Path, required=True)
    aud.add_argument("--splits", type=Path, nargs="+", required=True)
    aud.add_argument("--tol-m", type=float, default=LEAKAGE_TOL_M)

    args = parser.parse_args()
    try:
        if args.cmd == "generate":
            paths = generate_splits(args.out_dir, seed=args.seed)
            print(json.dumps({k: str(v) for k, v in paths.items()}, indent=2))
            return
        leaks, audited = _audit_dataset(args.dataset, args.splits, args.tol_m)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps({"dataset": str(args.dataset), "audited_episodes": audited,
                      "leak_count": len(leaks), "leaks": leaks}, indent=2))
    if leaks:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
