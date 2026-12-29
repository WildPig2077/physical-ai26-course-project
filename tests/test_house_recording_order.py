"""Offline tests against recorded RectLight samples, independent of Isaac Sim."""

import json
import runpy
from pathlib import Path

import pytest

MODULE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/diagnostics/house_recording_order.py"))
infer_order = MODULE["infer_order"]
SAMPLES = [
    [4784.94970703125, 5689.72900390625], [5119.88427734375, 5411.6181640625],
    [4922.33203125, 5816.28759765625], [5107.94580078125, 5660.66552734375],
]


def test_order_preserves_subset_index_after_gap():
    assert infer_order(SAMPLES, seed=101, num_envs=2, attempts=4) == [0, 1, 2, 3]
    assert infer_order([SAMPLES[3], SAMPLES[0]], seed=101, num_envs=2, attempts=4) == [3, 0]
    assert infer_order([[5155.20458984375, 5751.5732421875]], seed=202, num_envs=2, attempts=2) == [0]


@pytest.mark.parametrize("lights,seed,attempts", [
    ([], 101, 4), (SAMPLES*2, 101, 4), (SAMPLES, 202, 4), (SAMPLES, 101, 2),
    (SAMPLES, 101, 3), ([[2., float("nan")]], 101, 4), ([[4784.95, 5689.729]], 101, 4),
])
def test_order_rejects_ambiguous_or_unmatched_inputs(lights, seed, attempts):
    with pytest.raises(ValueError):
        infer_order(lights, seed=seed, num_envs=2, attempts=attempts)


def test_first_frame_only_and_unrecorded_attempt(tmp_path):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    for name in ("meta", "data"):
        (tmp_path / name).mkdir()
    (tmp_path / "meta/info.json").write_text(json.dumps({"total_episodes": 3}))
    rows = [
        {"episode_index": i, "frame_index": frame, "lighting.rect_light": SAMPLES[attempt],
         "observation.state": [0., 0., float(attempt)], "object_position.green_block": [3.3, .86, .4],
         "object_position.red_block": [3.44, .84, .37]}
        for i, attempt in enumerate([0, 1, 3]) for frame in (0, 1)
    ]
    pq.write_table(pa.Table.from_pylist(rows), tmp_path / "data/part.parquet")
    report = MODULE["audit_batch"](tmp_path, seed=101, num_envs=2, attempts=4)
    assert report["unmatched_attempt_indices"] == [2]
    assert [(r["round"], r["slot"]) for r in report["episodes"]] == [(0, 0), (0, 1), (1, 1)]
    assert [group["n"] for group in report["by_slot"]] == [1, 2]
