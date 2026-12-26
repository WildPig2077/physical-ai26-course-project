"""T012 checks against per-episode metadata and attempt source links."""

import csv
import importlib.util
import json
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
    log = AttemptLog(tmp_path / "recording", {"dataset_ref": str(dataset), "previous_episode_count": 2, "num_envs": 2})
    log.start_round([{"step": 0}, {"step": 0}])
    log.frame(0, 6, {"step": 6})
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
        "object_position.red_block": [[0, 0, 0], [0.02, 0, 0]],
    }), data / "file-000.parquet")
    log = AttemptLog(tmp_path / "swapped", {"dataset_ref": str(dataset), "previous_episode_count": 2, "num_envs": 2})
    log.start_round([{"step": 0}, {"step": 0}])
    for env_id, pos in enumerate(([0, 0, 0], [0.02, 0, 0])):
        log.frame(env_id, 6, {"step": 6, "objects": {"red_block": {"pos": pos}}})
    log.finish_round(6, [True, True], set())
    log.export(0, "written", "saved", 3)
    log.export(1, "written", "saved", 2)

    assert reconcile.summarize(log.directory)["issues"] == []
    assert reconcile.summarize(log.directory, verify_first_frame=True)["issues"] == [
        "swapped/0/1: episode 2 first frame position differs for red_block",
        "swapped/0/0: episode 3 first frame position differs for red_block",
    ]
