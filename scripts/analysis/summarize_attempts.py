"""Reconcile a T004 attempt batch with the LeRobot v3 episode metadata."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys


def _index_rows(dataset: Path) -> list[tuple[int, int]]:
    from pyarrow.parquet import ParquetFile

    rows = []
    for path in sorted((dataset / "meta" / "episodes").glob("chunk-*/*.parquet")):
        table = ParquetFile(path).read(columns=["episode_index", "length"])
        rows.extend((row["episode_index"], row["length"]) for row in table.to_pylist())
    return rows


def summarize(batch_dir: Path, dataset: Path | None = None, *, episode_end: int | None = None) -> dict:
    batch = json.loads((batch_dir / "batch.json").read_text(encoding="utf-8"))
    if batch["schema"] != "attempt-record/v1":
        raise ValueError(f"Unsupported schema: {batch['schema']}")
    dataset = dataset if dataset is not None else Path(batch["dataset_ref"])
    if not dataset.is_dir():
        raise FileNotFoundError(f"Dataset directory is unavailable: {dataset}")
    info = json.loads((dataset / "meta" / "info.json").read_text(encoding="utf-8"))
    total = info["total_episodes"]
    start = batch["previous_episode_count"]
    end = total if episode_end is None else episode_end
    if not 0 <= start <= end <= total:
        raise ValueError(f"Invalid batch interval [{start}, {end}) for {total} dataset episodes")

    issues = []
    dataset_indices = {}
    for index, frames in _index_rows(dataset):
        if start <= index < end:
            if index in dataset_indices:
                issues.append(f"dataset episode {index}: duplicate metadata index")
            dataset_indices[index] = frames
    for index in sorted(set(range(start, end)) - dataset_indices.keys()):
        issues.append(f"dataset episode {index}: missing episode metadata")

    scenes = {}
    with (batch_dir / "scenes.jsonl").open(encoding="utf-8") as file:
        for line in file:
            scene = json.loads(line)
            key = scene["run_id"], str(scene["round_id"]), str(scene["env_id"])
            ref = scene["scene_ref"]
            if ref in scenes:
                issues.append(f"{'/'.join(key)}: duplicate scene_ref {ref}")
            scenes[ref] = key, scene

    counts = Counter()
    per_env = defaultdict(Counter)
    outcomes = Counter()
    keys = set()
    sources = {}
    with (batch_dir / "attempts.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            key = row["run_id"], row["round_id"], row["env_id"]
            label = "/".join(key)
            if key in keys:
                issues.append(f"{label}: duplicate attempt key")
                continue
            keys.add(key)
            if key[0] != batch["run_id"] or any(not value.isdecimal() for value in key[1:]):
                issues.append(f"{label}: invalid attempt identity")
            if row["attempt_status"] == "not_run":
                if any(row[field] for field in ("sm_result", "saved_episode_index")) or row["included"] == "True":
                    issues.append(f"{label}: unstarted slot has a result")
                continue

            outcome = row["attempt_status"]
            judgement = row["sm_result"]
            write = row["write_status"]
            included = row["included"]
            missing = json.loads(row["missing_reasons"])
            value = row["valid_frame_count"]
            frames = int(value) if value.isdecimal() else 0
            if not value.isdecimal():
                issues.append(f"{label}: invalid valid_frame_count {value!r}")
            stage_counts = {
                "attempted": 1,
                "judged_success": int(judgement == "True"),
                "written": int(write == "written" and bool(row["saved_episode_index"])),
                "included": int(included == "True"),
                "judgement_unknown": int(not judgement and missing.get("sm_result", "").startswith("judgement_error")),
                "pending_review": int(write == "written" and not included),
                "unconfirmed_write": int(write == "unconfirmed"),
            }
            counts.update(stage_counts)
            per_env[key[2]].update(stage_counts)
            outcomes[outcome] += 1
            if row["dataset_ref"] != batch["dataset_ref"]:
                issues.append(f"{label}: dataset_ref differs from batch metadata")
            manifest_ref = row["manifest_ref"]
            if not manifest_ref or not (batch_dir / manifest_ref).is_file():
                issues.append(f"{label}: missing manifest source {manifest_ref!r}")
            source = scenes.get(row["scene_ref"])
            if source is None or source[0] != key or source[1].get("reset") is None:
                issues.append(f"{label}: missing or mismatched reset scene {row['scene_ref']!r}")
            elif frames > 0:
                first = source[1].get("first_frame")
                if not first or str(first.get("step")) != row["first_frame_step"]:
                    issues.append(f"{label}: missing or mismatched first frame scene")
            if outcome == "running" or write in {"pending", "unconfirmed"}:
                issues.append(f"{label}: unresolved attempt or export ({outcome}, {write})")
            if judgement not in {"True", "False", ""} or (not judgement and not missing.get("sm_result")):
                issues.append(f"{label}: invalid or unexplained end judgement")
            if (write != "pending" and not row["write_reason"]) or (included != "True" and not row["inclusion_reason"]):
                issues.append(f"{label}: missing write or inclusion reason")
            valid_adoption = write == "written" and judgement == "True" and outcome == "success"
            if included not in {"True", "False", ""} or (included == "True" and not valid_adoption):
                issues.append(f"{label}: invalid inclusion decision")
            value = row["saved_episode_index"]
            if (write == "written") != bool(value):
                issues.append(f"{label}: written status and saved_episode_index disagree")
            if not value:
                continue
            if not value.isdecimal():
                issues.append(f"{label}: invalid saved_episode_index {value!r}")
                continue
            index = int(value)
            if index in sources:
                issues.append(f"{label}: dataset episode {index} also claims {sources[index]}")
            sources[index] = label
            if index not in dataset_indices:
                issues.append(f"{label}: episode {index} missing from dataset interval [{start}, {end})")
            elif frames <= 0 or dataset_indices[index] != frames:
                issues.append(f"{label}: episode {index} frame count {dataset_indices[index]} != {frames}")
            if judgement != "True":
                issues.append(f"{label}: saved episode {index} without a successful end judgement")

    for ref, (key, _) in sorted(scenes.items()):
        if key not in keys:
            issues.append(f"{'/'.join(key)}: scene {ref} has no source attempt")
    for index in sorted(dataset_indices.keys() - sources.keys()):
        issues.append(f"dataset episode {index}: missing source attempt")

    def totals(values: Counter) -> dict:
        a, j, w, i = (values[k] for k in ("attempted", "judged_success", "written", "included"))
        return {
            "attempted": a, "judged_success": j, "written": w, "included": i,
            "attempted_minus_judged_success": a - j, "judged_success_minus_written": j - w,
            "written_minus_included": w - i, "judgement_unknown": values["judgement_unknown"],
            "pending_review": values["pending_review"], "unconfirmed_write": values["unconfirmed_write"],
        }

    return {
        "run_id": batch["run_id"], "dataset": str(dataset.resolve()), "episode_interval": [start, end],
        "counts": totals(counts), "outcomes": dict(outcomes),
        "environments": {env: totals(values) for env, values in sorted(per_env.items())}, "issues": issues,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path, help="Directory containing batch.json, attempts.csv and scenes.jsonl")
    parser.add_argument("--dataset", type=Path, help="Dataset root override for relocated files")
    parser.add_argument("--episode-end", type=int, help="Exclusive dataset count immediately after this batch")
    args = parser.parse_args()
    try:
        report = summarize(args.batch, args.dataset, episode_end=args.episode_end)
    except (OSError, ValueError, KeyError, ImportError) as exc:
        print(f"{args.batch}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    sys.exit(main())
