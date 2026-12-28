"""T012 checks against per-episode metadata and attempt source links."""

import csv
import importlib.util
import json
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


AttemptLog = load_module("attempt_log", "packages/simulator/src/simulator/utils/attempt_log.py").AttemptLog
reconcile = load_module("summarize_attempts", "scripts/analysis/summarize_attempts.py")


def scene(step, offset=0):
    pose = {"pos": [0, 0, 0], "rot": [1, 0, 0, 0]}
    objects = {name: deepcopy(pose) for name in reconcile.BLOCK_NAMES}
    objects["red_block"]["pos"][0] = offset
    return {"step": step, "objects": objects, "storage_box": pose}


@pytest.fixture
def batch(tmp_path):
    pa = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    dataset = tmp_path / "dataset"
    episodes = dataset / "meta/episodes/chunk-000"
    episodes.mkdir(parents=True)
    (dataset / "meta/info.json").write_text(json.dumps({"total_episodes": 4}))
    parquet.write_table(pa.table({"episode_index": [0, 1, 2, 3], "length": [6, 7, 1, 9]}),
                        episodes / "file-000.parquet")
    log = AttemptLog(tmp_path / "recording", {"dataset_ref": str(dataset), "previous_episode_count": 2, "num_envs": 2, "step_dt_s": 1 / 60})
    log.start_round([scene(0), scene(0)])
    log.frame(0, 6, scene(6))
    log.finish_round(6, [True, False], {1})
    log.export(0, "written", "saved", 2)
    log.export(1, "no_frames", "no_valid_frames")
    return log.directory


def test_interval_excludes_earlier_and_later_batches(batch):
    report = reconcile.summarize(batch, episode_end=3)
    assert report["issues"] == []
    assert report["counts"] == {
        "attempted": 2, "judged_success": 1, "written": 1, "included": 0,
        "attempted_minus_judged_success": 1, "judged_success_minus_written": 0,
        "written_minus_included": 1, "judgement_unknown": 0,
        "pending_review": 1, "unconfirmed_write": 0,
    }
    assert report["environments"]["0"]["written"] == 1
    assert report["environments"]["1"]["written"] == 0


def test_duplicate_and_missing_source_produce_keyed_errors(batch, monkeypatch, capsys):
    ledger = batch / "attempts.csv"
    with ledger.open(newline="") as file:
        reader = csv.DictReader(file)
        rows = list(reader)
        fields = reader.fieldnames
    with ledger.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows([rows[1], rows[1]])
    monkeypatch.setattr("sys.argv", ["summarize_attempts", str(batch), "--episode-end", "3"])
    assert reconcile.main() == 1
    assert json.loads(capsys.readouterr().out)["issues"] == [
        "recording/0/1: duplicate attempt key",
        "recording/0/0: missing attempt in started round",
        "recording/0/0: scene 0:0 has no source attempt",
        "dataset episode 2: missing source attempt",
    ]


@pytest.mark.parametrize("remove_round", [False, True])
def test_missing_attempt_and_scene_still_report_started_round(batch, remove_round):
    ledger = batch / "attempts.csv"
    header, saved, _ = ledger.read_text().splitlines()
    ledger.write_text(header + "\n" + ("" if remove_round else saved + "\n"))
    scenes = batch / "scenes.jsonl"
    scenes.write_text("" if remove_round else scenes.read_text().splitlines()[0] + "\n")

    issues = reconcile.summarize(batch, episode_end=3)["issues"]
    assert "recording/0/1: missing attempt in started round" in issues
    assert ("recording/0/0: missing attempt in started round" in issues) == remove_round
    assert not any("recording/1/" in issue for issue in issues)


def test_contradictions_produce_keyed_cli_errors(batch, monkeypatch, capsys):
    ledger = batch / "attempts.csv"
    with ledger.open(newline="") as file:
        rows = list(csv.DictReader(file))
    saved, failed = rows
    saved.update(end_step="5", attempt_status="success", included="True", inclusion_reason="")
    failed.update(valid_frame_count="4")
    with ledger.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(saved))
        writer.writeheader()
        writer.writerows(rows)
    scenes = batch / "scenes.jsonl"
    rows = list(map(json.loads, scenes.read_text().splitlines()))
    rows[0]["reset"] = {}
    scenes.write_text("".join(json.dumps(row) + "\n" for row in rows))

    monkeypatch.setattr("sys.argv", ["summarize_attempts", str(batch), "--episode-end", "3"])
    assert reconcile.main() == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert "recording/0/0: missing or mismatched reset scene '0:0'" in issues
    assert "recording/0/0: invalid start/first/last/end step order" in issues
    assert "recording/0/0: missing write or inclusion reason" in issues
    assert "recording/0/0: invalid inclusion decision" in issues
    assert "recording/0/1: no_frames contradicts valid_frame_count 4" in issues


def test_first_frame_readback_catches_equal_length_index_swap(tmp_path, batch):
    import pyarrow as pa
    import pyarrow.parquet as parquet

    dataset = tmp_path / "dataset"
    data = dataset / "data/chunk-000"
    data.mkdir(parents=True)
    (dataset / "meta/info.json").write_text(json.dumps({"total_episodes": 4}))
    parquet.write_table(pa.table({"episode_index": [2, 3], "length": [1, 1]}),
                        dataset / "meta/episodes/chunk-000/file-000.parquet")
    parquet.write_table(pa.table({
        "episode_index": [2, 3], "frame_index": [0, 0],
        "object_position.green_block": [[0, 0, 0], [0, 0, 0]],
        "object_position.blue_block": [[0, 0, 0], [0, 0, 0]],
        "object_position.red_block": [[0, 0, 0], [0.02, 0, 0]],
    }), data / "file-000.parquet")
    log = AttemptLog(tmp_path / "swapped", {"dataset_ref": str(dataset), "previous_episode_count": 2, "num_envs": 2, "step_dt_s": 1 / 60})
    log.start_round([scene(0), scene(0)])
    for env_id, offset in enumerate((0, 0.02)):
        log.frame(env_id, 6, scene(6, offset))
    log.finish_round(6, [True, True], set())
    log.export(0, "written", "saved", 3)
    log.export(1, "written", "saved", 2)

    assert reconcile.summarize(log.directory)["issues"] == []
    assert reconcile.summarize(log.directory, verify_first_frame=True)["issues"] == [
        "swapped/0/1: episode 2 first frame position differs for red_block",
        "swapped/0/0: episode 3 first frame position differs for red_block",
    ]


@pytest.mark.parametrize("first_success_step, adopted", [("3600", 1), ("3601", 0), ("", 0)])
def test_adoption_requires_timely_evidence_even_without_round_count(batch, first_success_step, adopted):
    metadata = batch / "batch.json"
    values = json.loads(metadata.read_text())
    del values["started_round_count"]
    metadata.write_text(json.dumps(values))
    ledger = batch / "attempts.csv"
    with ledger.open(newline="") as file:
        rows = list(csv.DictReader(file))
    rows[0].update(
        attempt_status="success", end_step="3601", first_success_step=first_success_step,
        included="True", inclusion_reason="quality_passed",
    )
    with ledger.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = reconcile.summarize(batch, episode_end=3)
    assert report["counts"]["included"] == adopted
    assert bool(report["issues"]) == (first_success_step == "3601")
    assert report["pending_adoption_evidence"] == ([] if first_success_step else ["recording/0/0"])


def test_noncanonical_attempts_and_missing_poses_or_status_produce_keyed_errors(batch):
    ledger = batch / "attempts.csv"
    with ledger.open(newline="") as file:
        rows = list(csv.DictReader(file))
    rows[1]["write_status"] = ""
    rows.append({**rows[1], "env_id": "01", "scene_ref": "padded"})
    with ledger.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    scenes = batch / "scenes.jsonl"
    values = list(map(json.loads, scenes.read_text().splitlines()))
    values[1]["reset"] = {"step": 0}
    del values[0]["first_frame"]["objects"]["red_block"]
    del values[0]["first_frame"]["storage_box"]
    values.append({**values[1], "env_id": "01", "scene_ref": "padded"})
    scenes.write_text("".join(json.dumps(row) + "\n" for row in values))
    report = reconcile.summarize(batch, episode_end=3, verify_first_frame=True)
    assert report["counts"]["attempted"] == 2
    assert set(report["issues"]) >= {
        "recording/0/01: invalid attempt identity",
        "recording/0/01: invalid scene identity",
        "recording/0/1: invalid write status ''",
        "recording/0/1: missing reset.objects.green_block.pos without a reason",
        "recording/0/0: missing first_frame.objects.red_block.pos without a reason",
        "recording/0/0: missing first_frame.storage_box.rot without a reason",
    }


@pytest.mark.parametrize("included,reason,adopted,pending,invalid", [
    ("True", "quality_passed", 1, 0, False),
    ("True", "awaiting_quality_review", 0, 1, True),
    ("True", " awaiting_readback ", 0, 1, True),
    ("True", "awaiting_export", 0, 1, True),
    ("True", " ", 0, 0, True),
    ("False", "quality_rejected", 0, 0, False),
    ("", "awaiting_quality_review", 0, 1, False),
])
def test_quality_decision_is_distinct_from_pending_review(batch, monkeypatch, capsys,
                                                         included, reason, adopted, pending, invalid):
    ledger = batch / "attempts.csv"
    with ledger.open(newline="") as file:
        rows = list(csv.DictReader(file))
    rows[0].update(attempt_status="success", end_step="3600", first_success_step="3600",
                   included=included, inclusion_reason=reason)
    with ledger.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    monkeypatch.setattr("sys.argv", ["summarize_attempts", str(batch), "--episode-end", "3"])
    assert reconcile.main() == int(invalid)
    report = json.loads(capsys.readouterr().out)
    assert report["counts"]["included"] == adopted
    assert report["counts"]["pending_review"] == pending
    if invalid:
        assert "recording/0/0: invalid inclusion decision" in report["issues"]


@pytest.mark.parametrize("changes,problem", [
    ({"valid_frame_count": "4"}, "frame count exceeds first/last control step interval"),
    ({"sm_result_step": "7"}, "invalid end judgement step"),
    ({"sm_result_step": ""}, "invalid end judgement step"),
    ({"sm_result_source": " "}, "missing end judgement source"),
    ({"end_reason": ""}, "missing end reason"),
])
def test_frame_and_judgement_consistency(batch, changes, problem, monkeypatch, capsys):
    ledger = batch / "attempts.csv"
    with ledger.open(newline="") as file:
        rows = list(csv.DictReader(file))
    rows[0].update(changes)
    if "valid_frame_count" in changes:
        import pyarrow as pa
        import pyarrow.parquet as parquet

        dataset = Path(json.loads((batch / "batch.json").read_text())["dataset_ref"])
        parquet.write_table(pa.table({"episode_index": [0, 1, 2, 3], "length": [6, 7, 4, 9]}),
                            dataset / "meta/episodes/chunk-000/file-000.parquet")
    with ledger.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    monkeypatch.setattr("sys.argv", ["summarize_attempts", str(batch), "--episode-end", "3"])
    assert reconcile.main() == 1
    report = json.loads(capsys.readouterr().out)
    assert report["issues"] == [f"recording/0/0: {problem}"]


@pytest.mark.parametrize(
    "source, end_step, expected_method, timely",
    [
        ("ToyBlocksCollectionStateMachine.success_mask", 2430, "terminal_geometry_upper_bound", True),
        ("ToyBlocksCollectionStateMachine.success_mask", 3600, "terminal_geometry_upper_bound", True),
        ("ToyBlocksCollectionStateMachine.success_mask", 3601, "terminal_geometry_upper_bound", False),
        ("teleop_operator", 2430, None, False),
    ],
)
def test_terminal_geometry_bounds_time_without_inventing_first_success(
    batch, source, end_step, expected_method, timely,
):
    path = batch / "attempts.csv"
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    rows[0].update(
        sm_result_source=source,
        attempt_status="unknown",
        end_reason="completed",
        end_step=str(end_step),
        sm_result_step=str(end_step),
        included="True" if timely else "",
        inclusion_reason="quality_passed" if timely else "awaiting_quality_review",
    )
    missing = json.loads(rows[0]["missing_reasons"])
    missing["attempt_status"] = "first_success_not_measured"
    rows[0]["missing_reasons"] = json.dumps(missing)
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    report = reconcile.summarize(batch, episode_end=3)
    candidate, = report["timing_candidates"]
    assert report["issues"] == []
    assert report["counts"]["included"] == int(timely)
    assert candidate["within_60s"] is timely
    assert candidate["ready_for_quality_review"] is False  # First-frame readback was not requested.
    if expected_method:
        assert candidate["timing"]["method"] == expected_method
        assert candidate["timing"]["success_upper_bound_s"] == pytest.approx(end_step / 60)
        assert "first_success_s" not in candidate["timing"]
    else:
        assert candidate["timing"] is None
    assert rows[0]["first_success_step"] == ""


def test_fifty_written_episodes_are_checked_individually(tmp_path):
    pa = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    dataset = tmp_path / "dataset"
    episodes = dataset / "meta/episodes/chunk-000"
    data = dataset / "data/chunk-000"
    episodes.mkdir(parents=True)
    data.mkdir(parents=True)
    indices = list(range(50))
    (dataset / "meta/info.json").write_text(json.dumps({"total_episodes": len(indices)}))
    parquet.write_table(pa.table({"episode_index": indices, "length": [1] * len(indices)}), episodes / "file-000.parquet")
    positions = {f"object_position.{name}": [[0, 0, 0]] * len(indices) for name in reconcile.BLOCK_NAMES}
    positions["object_position.red_block"][-1] = [1, 0, 0]
    parquet.write_table(
        pa.table({"episode_index": indices, "frame_index": [0] * len(indices), **positions}),
        data / "file-000.parquet",
    )
    log = AttemptLog(tmp_path / "batch", {
        "dataset_ref": str(dataset), "previous_episode_count": 0, "num_envs": 1, "step_dt_s": 1 / 60,
    })
    for index in indices:
        log.start_round([scene(0)])
        log.frame(0, 6, scene(6))
        log.finish_round(2430, [True], set())
        log.export(0, "written", "saved", index)

    report = reconcile.summarize(log.directory, verify_first_frame=True)
    assert report["counts"]["written"] == 50
    assert report["counts"]["included"] == 0
    assert report["ready_for_quality_review_count"] == 49
    assert report["issues"] == ["batch/49/0: episode 49 first frame position differs for red_block"]
