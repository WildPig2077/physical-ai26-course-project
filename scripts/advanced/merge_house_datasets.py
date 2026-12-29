"""Merge two or more local LeRobot v3 datasets using lerobot.datasets.dataset_tools.merge_datasets."""

from __future__ import annotations

import argparse
import os
from pathlib import Path


def checked_paths(inputs: list[Path], output: Path) -> tuple[list[Path], Path]:
    """Require distinct local inputs and a separate new output. Never replace existing data."""
    roots = [p.resolve(strict=True) for p in inputs]
    if len(set(roots)) != len(roots) or len(roots) < 2:
        raise ValueError("Provide at least two distinct local datasets")
    for root in roots:
        if not (root / "meta" / "info.json").is_file():
            raise ValueError(f"No LeRobot metadata in {root}")
    target = output.resolve()
    if output.is_symlink() or target.exists():
        raise FileExistsError(f"Use a new output directory: {target}")
    if any(root in target.parents or target in root.parents for root in roots):
        raise ValueError("Output must be separate from every input")
    return roots, target


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge local LeRobot v3 datasets cleanly.")
    parser.add_argument("--inputs", type=Path, nargs="+", required=True, help="Local dataset directories.")
    parser.add_argument("--repo-ids", type=str, nargs="+", required=True, help="Repo IDs matching --inputs.")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--out-repo-id", type=str, required=True)
    args = parser.parse_args()

    if len(args.inputs) != len(args.repo_ids):
        raise ValueError("--inputs and --repo-ids must have the same length")
    roots, output = checked_paths(args.inputs, args.out_dir)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from lerobot.datasets.dataset_tools import merge_datasets
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    datasets = [
        LeRobotDataset(repo_id=rid, root=str(root), video_backend="pyav")
        for rid, root in zip(args.repo_ids, roots, strict=True)
    ]
    merged = merge_datasets(datasets=datasets, output_repo_id=args.out_repo_id, output_dir=output)
    print(
        f"Merged {len(datasets)} datasets -> {args.out_dir}: "
        f"episodes={merged.meta.total_episodes}, frames={merged.meta.total_frames}, fps={merged.meta.fps}",
        flush=True,
    )


if __name__ == "__main__":
    main()
