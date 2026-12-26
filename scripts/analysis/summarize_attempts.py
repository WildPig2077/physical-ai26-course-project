"""Reconcile a T004 attempt batch with LeRobot v3 metadata and optional first-frame readback."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from math import isclose
from pathlib import Path
import sys


def _index_rows(dataset: Path) -> list[tuple[int, int]]:
    from pyarrow.parquet import ParquetFile

    rows = []
    for path in sorted((dataset / "meta" / "episodes").glob("chunk-*/*.parquet")):
        table = ParquetFile(path).read(columns=["episode_index", "length"])
        rows.extend((row["episode_index"], row["length"]) for row in table.to_pylist())
    return rows


def _check_first_frames(dataset: Path, expected: dict) -> list[str]:
    from pyarrow.parquet import ParquetFile

    columns = sorted({f"object_position.{name}" for _, objects in expected.values() for name in objects})
    issues = []
    seen = set()
    for path in sorted((dataset / "data").glob("chunk-*/*.parquet")):
        for batch in ParquetFile(path).iter_batches(columns=["episode_index", "frame_index", *columns]):
            for row in batch.to_pylist():
                index = row["episode_index"]
                if row["frame_index"] != 0 or index not in expected:
                    continue
                label, objects = expected[index]
                if index in seen:
                    issues.append(f"{label}: duplicate first dataset frame for episode {index}")
                seen.add(index)
                for name, pose in objects.items():
                    actual = row.get(f"object_position.{name}")
                    position = pose.get("pos") if isinstance(pose, dict) else None
                    if not isinstance(position, list) or len(position) != 3:
                        issues.append(f"{label}: missing or invalid first scene position for {name}")
                    elif actual is None or len(actual) != 3 or not all(
                        isinstance(a, (int, float)) and isinstance(b, (int, float)) and isclose(a, b, rel_tol=0, abs_tol=1e-6)
                        for a, b in zip(actual, position, strict=True)
                    ):
                        issues.append(f"{label}: episode {index} first frame position differs for {name}")
    for index in sorted(expected.keys() - seen):
        issues.append(f"{expected[index][0]}: missing first dataset frame for episode {index}")
    return issues


def summarize(
    batch_dir: Path, dataset: Path | None = None, *, episode_end: int | None = None, verify_first_frame: bool = False,
) -> dict:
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

    num_envs = batch["num_envs"]
    if type(num_envs) is not int or num_envs <= 0:
        raise ValueError("num_envs must be a positive integer")
    started_round_count = batch.get("started_round_count")
    if started_round_count is not None and (type(started_round_count) is not int or started_round_count < 0):
        raise ValueError("started_round_count must be a non-negative integer")

    counts = Counter()
    per_env = defaultdict(Counter)
    outcomes = Counter()
    keys = set()
    sources = {}
    first_frames = {}
    started_keys = set()
    with (batch_dir / "attempts.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            key = row["run_id"], row["round_id"], row["env_id"]
            label = "/".join(key)
            if key in keys:
                issues.append(f"{label}: duplicate attempt key")
                continue
            keys.add(key)
            if (
                key[0] != batch["run_id"] or any(not value.isdecimal() for value in key[1:])
                or int(key[2]) >= num_envs
            ):
                issues.append(f"{label}: invalid attempt identity")
            if row["attempt_status"] == "not_run":
                if any(row[field] for field in ("sm_result", "saved_episode_index")) or row["included"] == "True":
                    issues.append(f"{label}: unstarted slot has a result")
                continue

            started_keys.add(key)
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
            reset = source[1].get("reset") if source and source[0] == key else None
            first = source[1].get("first_frame") if source and source[0] == key else None
            if not isinstance(reset, dict) or str(reset.get("step")) != row["start_step"] or reset.get("step") is None:
                issues.append(f"{label}: missing or mismatched reset scene {row['scene_ref']!r}")
            if frames > 0:
                if not isinstance(first, dict) or "step" not in first or str(first["step"]) != row["first_frame_step"]:
                    issues.append(f"{label}: missing or mismatched first frame scene")
                steps = [row[name] for name in ("start_step", "first_frame_step", "last_frame_step", "end_step")]
                if not all(step.isdecimal() for step in steps):
                    issues.append(f"{label}: missing or invalid frame/control steps")
                elif list(map(int, steps)) != sorted(map(int, steps)):
                    issues.append(f"{label}: invalid start/first/last/end step order")
            elif first is not None or row["first_frame_step"] or row["last_frame_step"]:
                issues.append(f"{label}: first or last frame recorded with zero valid frames")
            if (write == "no_frames" and frames > 0) or (write == "written" and frames == 0):
                issues.append(f"{label}: {write} contradicts valid_frame_count {frames}")
            if outcome not in {"success", "failed", "aborted", "unknown", "running"}:
                issues.append(f"{label}: invalid attempt status {outcome!r}")
            if outcome == "running" or write in {"pending", "unconfirmed"}:
                issues.append(f"{label}: unresolved attempt or export ({outcome}, {write})")
            if outcome == "unknown" and not (missing.get("attempt_status") or missing.get("sm_result")):
                issues.append(f"{label}: unknown task result without a reason")
            if judgement not in {"True", "False", ""} or (not judgement and not missing.get("sm_result")):
                issues.append(f"{label}: invalid or unexplained end judgement")
            if (write != "pending" and not row["write_reason"].strip()) or not row["inclusion_reason"].strip():
                issues.append(f"{label}: missing write or inclusion reason")
            valid_adoption = write == "written" and judgement == "True" and outcome == "success" and frames > 0
            if started_round_count is not None and included == "True":
                success_steps = [row[name] for name in ("start_step", "first_success_step", "end_step")]
                valid_adoption = valid_adoption and all(step.isdecimal() for step in success_steps)
                valid_adoption = valid_adoption and list(map(int, success_steps)) == sorted(map(int, success_steps))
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

            if verify_first_frame:
                objects = first.get("objects") if isinstance(first, dict) else None
                if not isinstance(objects, dict) or not objects:
                    issues.append(f"{label}: missing object positions for first-frame readback")
                else:
                    first_frames[index] = label, objects

    observed_rounds = {
        int(key[1]) for key in started_keys | {key for key, _ in scenes.values()}
        if key[0] == batch["run_id"] and key[1].isdecimal()
    }
    if started_round_count is None:
        # Older batches did not persist the round count independently.
        started_round_count = max(observed_rounds, default=-1) + 1
    for round_id in sorted(r for r in observed_rounds if r >= started_round_count):
        issues.append(f"{batch['run_id']}/{round_id}: records beyond the last started round")
    for round_id in range(started_round_count):
        for env_id in range(num_envs):
            key = batch["run_id"], str(round_id), str(env_id)
            if key not in started_keys:
                issues.append(f"{'/'.join(key)}: missing attempt in started round")

    for ref, (key, _) in sorted(scenes.items()):
        if key not in keys:
            issues.append(f"{'/'.join(key)}: scene {ref} has no source attempt")
    for index in sorted(dataset_indices.keys() - sources.keys()):
        issues.append(f"dataset episode {index}: missing source attempt")

    if first_frames:
        issues.extend(_check_first_frames(dataset, first_frames))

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
    parser.add_argument("--verify-first-frame", action="store_true", help="Check saved first-frame object positions")
    args = parser.parse_args()
    try:
        report = summarize(args.batch, args.dataset, episode_end=args.episode_end, verify_first_frame=args.verify_first_frame)
    except (OSError, ValueError, KeyError, ImportError) as exc:
        print(f"{args.batch}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    sys.exit(main())
