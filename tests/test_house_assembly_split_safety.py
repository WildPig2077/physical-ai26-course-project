"""Synthetic split and leakage checks, with all generated files in pytest's temp directory."""

from __future__ import annotations

import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

pa = pytest.importorskip("pyarrow")
pq = pytest.importorskip("pyarrow.parquet")
splits = importlib.import_module("scripts.advanced.house_assembly_splits")


@pytest.fixture
def split(tmp_path):
    path = tmp_path / "synthetic.json"
    case = dict(case_id="a", category="synthetic", instruction="stack", lighting=[5000., 5600.],
                green_xy=[0., 0.], red_xy=[1., 0.], delta_xy=[1., 0.])
    path.write_text(json.dumps(dict(seed=1, count=1, cases=[case])), encoding="utf-8")
    return path


def row(ep=0, frame=0, green_x=0., red_y=0.):
    return {"episode_index": ep, "frame_index": frame,
            "object_position.green_block": [green_x, 0., .4],
            "object_position.red_block": [1., red_y, .37]}


def shard(root, rows, name="one"):
    folder = root / "data/chunk-000"
    folder.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(rows) if rows else pa.Table.from_pylist([row()]).slice(0, 0)
    pq.write_table(table, folder / f"{name}.parquet")


def cli(root, *args):
    return subprocess.run([sys.executable, "-B", str(Path(splits.__file__).resolve()), *args],
                          cwd=root, capture_output=True, text=True, check=False)


@pytest.mark.parametrize("name", ["dev_cases.json", "heldout_cases.json", "sha256.json"])
def test_no_partial_write_when_any_target_exists(tmp_path, name):
    existing = tmp_path / name
    existing.write_bytes(b"frozen")
    with pytest.raises(FileExistsError, match="--out-dir"):
        splits.generate_splits(tmp_path)
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_bytes() == b"frozen"


def test_generate_reproduces_manifest_and_refuses_second_run(tmp_path):
    out = tmp_path / "fresh"
    paths = splits.generate_splits(out)
    manifest = json.loads(paths["sha256.json"].read_bytes())
    before = {name: path.read_bytes() for name, path in paths.items()}
    for name, count in (("dev_cases.json", 20), ("heldout_cases.json", 30)):
        assert manifest[name] == hashlib.sha256(before[name]).hexdigest()
        assert b"\r\n" in before[name]
        assert len(splits.read_cases(paths[name])[0]) == count
    result = cli(tmp_path, "generate", "--out-dir", out, "--seed", "2")
    assert result.returncode == 2 and "--out-dir" in result.stderr
    assert before == {name: path.read_bytes() for name, path in paths.items()}


def test_audit_uses_frozen_manifest_and_accepts_newline_conversion(tmp_path):
    shard(tmp_path, [row()])
    frozen = splits.generate_splits(tmp_path / "fresh")["dev_cases.json"]
    frozen.write_bytes(frozen.read_bytes().replace(b"\r\n", b"\n"))
    assert splits.audit_dataset_leakage(tmp_path, [frozen]) == []
    frozen.write_bytes(frozen.read_bytes() + b" ")
    with pytest.raises(ValueError, match="SHA-256"):
        splits.audit_dataset_leakage(tmp_path, [frozen])
    frozen.with_name("sha256.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="Missing SHA-256"):
        splits.audit_dataset_leakage(tmp_path, [frozen])


def test_no_split_or_empty_cases_cannot_pass(tmp_path, split):
    shard(tmp_path, [row()])
    with pytest.raises(ValueError, match="split file"):
        splits.audit_dataset_leakage(tmp_path, [])
    split.write_bytes(b'{"cases": [], "count": 0, "seed": 1}')
    with pytest.raises(ValueError, match="split count"):
        splits.audit_dataset_leakage(tmp_path, [split])


def test_missing_audit_columns_rejected(tmp_path, split):
    invalid = row()
    del invalid["object_position.red_block"]
    shard(tmp_path, [invalid])
    with pytest.raises(ValueError, match="Missing required audit columns"):
        splits.audit_dataset_leakage(tmp_path, [split])


@pytest.mark.parametrize("tol", [-1., float("nan"), float("inf")])
def test_invalid_tolerance(tmp_path, split, tol):
    shard(tmp_path, [row()])
    with pytest.raises(ValueError, match="Tolerance"):
        splits.audit_dataset_leakage(tmp_path, [split], tol)


def test_starts_required_once_across_shards(tmp_path, split):
    with pytest.raises(ValueError, match="No episode"):
        splits.audit_dataset_leakage(tmp_path, [split])
    shard(tmp_path, [])
    with pytest.raises(ValueError, match="No episode"):
        splits.audit_dataset_leakage(tmp_path, [split])
    shard(tmp_path, [row(), row(1, 1)])
    with pytest.raises(ValueError, match="Missing frame 0"):
        splits.audit_dataset_leakage(tmp_path, [split])
    shard(tmp_path, [row(1), row(0, 1)], "two")
    assert len(splits.audit_dataset_leakage(tmp_path, [split], 0.)) == 2
    shard(tmp_path, [row(1)], "three")
    with pytest.raises(ValueError, match="Duplicate frame 0"):
        splits.audit_dataset_leakage(tmp_path, [split])


@pytest.mark.parametrize(("key", "bad"), [
    ("episode_index", None), ("episode_index", -1), ("frame_index", False), ("frame_index", 0.5),
    ("object_position.green_block", [0.]), ("object_position.green_block", [float("inf"), 0.]),
    ("object_position.red_block", None), ("object_position.red_block", [1., float("nan")]),
])
def test_invalid_episode_or_position(tmp_path, split, key, bad):
    shard(tmp_path, [{**row(), key: bad}])
    with pytest.raises(ValueError, match="Invalid"):
        splits.audit_dataset_leakage(tmp_path, [split])


@pytest.mark.parametrize("key", ["total_frames", "total_episodes"])
def test_missing_shard_detected_from_metadata(tmp_path, split, key):
    shard(tmp_path, [row(green_x=1.)])
    (tmp_path / "meta").mkdir()
    (tmp_path / "meta/info.json").write_text(json.dumps({key: 2}), encoding="utf-8")
    with pytest.raises(ValueError, match=key):
        splits.audit_dataset_leakage(tmp_path, [split])


def test_cli_distinguishes_invalid_clean_and_leaking_datasets(tmp_path, split):
    args = ("audit", "--dataset", tmp_path, "--splits", split, "--tol-m", "0.01")
    invalid = cli(tmp_path, *args)
    assert invalid.returncode == 2 and "No episode" in invalid.stderr and not invalid.stdout
    shard(tmp_path, [row(green_x=.011), row(0, 1), row(1, red_y=.011)])
    clean = cli(tmp_path, *args)
    assert clean.returncode == 0
    assert json.loads(clean.stdout) == dict(dataset=str(tmp_path), audited_episodes=2, leak_count=0, leaks=[])
    shard(tmp_path, [row(2, green_x=.01, red_y=.009)], "two")
    leaking = cli(tmp_path, *args)
    assert leaking.returncode == 1
    report = json.loads(leaking.stdout)
    assert report["audited_episodes"] == 3 and report["leak_count"] == 1
    assert report["leaks"] == [dict(episode_index=2, split=split.name, case_id="a", max_xy_dist_m=.01)]
