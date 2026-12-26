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
    log = AttemptLog(tmp_path / "recording", {"dataset_ref": str(dataset), "previous_episode_count": 2})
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
        "recording/0/0: scene 0:0 has no source attempt",
        "dataset episode 2: missing source attempt",
    ]
