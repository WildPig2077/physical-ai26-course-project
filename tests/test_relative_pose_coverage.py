"""End-to-end tests for the Advanced Level RelativePoseAxis verifier, SHACL rules, figures, and SPARQL queries."""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from data_verification import (
    StoreError,
    compare_store,
    format_check,
    ingest_dataset,
    load_spec,
    query,
    verify_store,
)
from data_verification.dataset import OBJECT_POSITION_KEY_PREFIX, OBJECT_POSITION_NAMES
from data_verification.figures import save_figures

ROOT = Path(__file__).resolve().parents[1]

REL_SPEC = """
@prefix cp:   <http://taica.course/cp/ontology#> .
@prefix spec: <http://taica.course/cp/spec/test#> .

spec:rel_axis a cp:RelativePoseAxis ; cp:hasRequirement spec:red_to_green .
spec:red_src a cp:TaskObject ; cp:name "red_block" .
spec:green_tgt a cp:TaskObject ; cp:name "green_block" .
spec:red_to_green a cp:RelativePositionRequirement ;
    cp:hasSourceObject spec:red_src ;
    cp:hasTargetObject spec:green_tgt ;
    cp:minEpisodesPerCell 1 ;
    cp:hasRelativeArea spec:rel_area .
spec:rel_area a cp:RelativeAreaConfiguration ;
    cp:deltaXMin -0.24 ; cp:deltaXMax 0.24 ;
    cp:deltaYMin -0.16 ; cp:deltaYMax 0.16 ;
    cp:hasRelativeGrid spec:rel_grid .
spec:rel_grid a cp:RelativeCoverageGrid ; cp:numCellW 4 ; cp:numCellH 2 .
"""

ABS_SPEC = """
@prefix cp:   <http://taica.course/cp/ontology#> .
@prefix spec: <http://taica.course/cp/spec/abs#> .

spec:abs_axis a cp:ObjectPoseAxis ;
    cp:hasRequirement spec:green_req , spec:red_req .
spec:green_obj a cp:TaskObject ; cp:name "green_block" .
spec:red_obj a cp:TaskObject ; cp:name "red_block" .
spec:green_req a cp:ObjectPositionRequirement ;
    cp:hasTaskObject spec:green_obj ;
    cp:minEpisodesPerCell 1 ;
    cp:hasAreaConfiguration spec:green_area .
spec:green_area a cp:AreaConfiguration ;
    cp:areaXMin 3.10 ; cp:areaXMax 3.60 ;
    cp:areaYMin 0.70 ; cp:areaYMax 1.02 ;
    cp:hasCoverageGrid spec:green_grid .
spec:green_grid a cp:CoverageGrid ; cp:numCellW 2 ; cp:numCellH 2 .
spec:red_req a cp:ObjectPositionRequirement ;
    cp:hasTaskObject spec:red_obj ;
    cp:minEpisodesPerCell 1 ;
    cp:hasAreaConfiguration spec:red_area .
spec:red_area a cp:AreaConfiguration ;
    cp:areaXMin 3.10 ; cp:areaXMax 3.60 ;
    cp:areaYMin 0.70 ; cp:areaYMax 1.02 ;
    cp:hasCoverageGrid spec:red_grid .
spec:red_grid a cp:CoverageGrid ; cp:numCellW 2 ; cp:numCellH 2 .
"""


def _write_house_dataset(root: Path, pairs: list[tuple[tuple[float, float], tuple[float, float]]]) -> Path:
    """Create a synthetic LeRobot v3 dataset from (green_xy, red_xy) initial positions."""
    features = {
        "observation.state": {"dtype": "float32", "shape": [9], "names": None},
        f"{OBJECT_POSITION_KEY_PREFIX}green_block": {"dtype": "float32", "shape": [3], "names": OBJECT_POSITION_NAMES},
        f"{OBJECT_POSITION_KEY_PREFIX}red_block": {"dtype": "float32", "shape": [3], "names": OBJECT_POSITION_NAMES},
    }
    (root / "meta").mkdir(parents=True, exist_ok=True)
    (root / "meta" / "info.json").write_text(
        json.dumps({"codebase_version": "v3.0", "fps": 60, "robot_type": "franka_panda", "features": features})
    )
    cols: dict[str, list] = {
        "episode_index": [],
        "frame_index": [],
        f"{OBJECT_POSITION_KEY_PREFIX}green_block": [],
        f"{OBJECT_POSITION_KEY_PREFIX}red_block": [],
    }
    for ep, (gxy, rxy) in enumerate(pairs):
        for frame in range(2):
            cols["episode_index"].append(ep)
            cols["frame_index"].append(frame)
            cols[f"{OBJECT_POSITION_KEY_PREFIX}green_block"].append([gxy[0], gxy[1], 0.40])
            cols[f"{OBJECT_POSITION_KEY_PREFIX}red_block"].append([rxy[0], rxy[1], 0.37])
    (root / "data" / "chunk-000").mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table(cols), root / "data" / "chunk-000" / "file-000.parquet")
    return root


def _write_rollout_log(path: Path, runs: list[tuple[str, tuple[float, float], tuple[float, float]]]) -> Path:
    lines = [
        json.dumps(
            {
                "type": "header",
                "version": 1,
                "eval_file": "eval/house_assembly_eval.py",
                "eval_sha256": "0" * 64,
                "task": "Advanced-HouseAssembly-Eval-v0",
                "seed": 42,
                "checkpoint": "checkpoints/house_act",
                "num_envs": 1,
                "episode_length_s": 20,
                "robot_base": {"pos": [3.3, 0.35, 0.28], "rot": [0.707, 0.0, 0.0, 0.707]},
                "fixed_objects": {},
            }
        )
    ]
    for idx, (status, gxy, rxy) in enumerate(runs):
        lines.append(
            json.dumps(
                {
                    "type": "episode",
                    "episode": idx,
                    "status": status,
                    "factors": {
                        "object_position": {
                            "green_block": [gxy[0], gxy[1], 0.40],
                            "red_block": [rxy[0], rxy[1], 0.37],
                        }
                    },
                    "instruction": "pick up the triangle and stack it on top of the bridge.",
                }
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_iteration1_gap_detection_and_iteration2_refill_closure(tmp_path: Path) -> None:
    # Iteration 1: red_block is ALWAYS to the right of green_block (dx > 0 -> columns i=2, 3 only).
    iter1_pairs = [
        ((3.25, 0.86), (3.31, 0.78)),  # dx=+0.06 (i=2), dy=-0.08 (j=0)
        ((3.25, 0.86), (3.43, 0.78)),  # dx=+0.18 (i=3), dy=-0.08 (j=0)
        ((3.25, 0.86), (3.31, 0.94)),  # dx=+0.06 (i=2), dy=+0.08 (j=1)
        ((3.25, 0.86), (3.43, 0.94)),  # dx=+0.18 (i=3), dy=+0.08 (j=1)
    ]
    ds1 = _write_house_dataset(tmp_path / "ds_iter1", iter1_pairs)
    store1, _ = ingest_dataset(ds1, tmp_path / "stores")
    rel_spec = tmp_path / "relative_pose.ttl"
    rel_spec.write_text(REL_SPEC, encoding="utf-8")

    res1 = verify_store(store1, [rel_spec])
    (rep1,) = res1.checks
    assert not rep1.passed
    assert len(rep1.violations) == 4  # missing left-side cells i=0,1 across j=0,1
    assert all(f.verifier == "relative_pose" for f in rep1.violations)

    # SPARQL query lists the exact 4 uncovered relative cells
    q_uncovered = (ROOT / "queries/uncovered_relative_pose.rq").read_text(encoding="utf-8")
    q_rows = json.loads(query(store1, q_uncovered, fmt="json"))
    assert len(q_rows) == 4
    missing_ij = {(int(r["i"]), int(r["j"])) for r in q_rows}
    assert missing_ij == {(0, 0), (1, 0), (0, 1), (1, 1)}

    # Rollout comparison: covered right-side runs succeed (2/2), uncovered left-side runs fail (0/2)
    log_path = _write_rollout_log(
        tmp_path / "rollout.jsonl",
        [
            ("succeeded", (3.25, 0.86), (3.42, 0.78)),  # dx=+0.17 (covered)
            ("succeeded", (3.25, 0.86), (3.32, 0.94)),  # dx=+0.07 (covered)
            ("failed", (3.45, 0.86), (3.27, 0.78)),  # dx=-0.18 (uncovered i=0, j=0)
            ("failed", (3.45, 0.86), (3.39, 0.94)),  # dx=-0.06 (uncovered i=1, j=1)
        ],
    )
    cmp_res = compare_store(store1, [rel_spec], [log_path])
    (cmp1,) = cmp_res.comparisons
    assert cmp1.runs_in_distribution == 2
    assert cmp1.successes_in_distribution == 2
    assert (cmp1.successes - cmp1.successes_in_distribution) == 0
    assert cmp1.axes[0].hint_lines()

    q_failed = (ROOT / "queries/failed_runs_relative_pose.rq").read_text(encoding="utf-8")
    failed_rows = json.loads(query(store1, q_failed, fmt="json"))
    assert [(int(r["runIndex"]), int(r["i"]), int(r["j"])) for r in failed_rows] == [(2, 0, 0), (3, 1, 1)]

    # Figures render for both verify and compare without error
    figs_v = save_figures(store1.root, res1, checks=True, comparisons=False)
    figs_c = save_figures(store1.root, cmp_res, checks=False, comparisons=True)
    assert len(figs_v) == 1 and figs_v[0].is_file()
    assert len(figs_c) == 1 and figs_c[0].is_file()

    # Iteration 2: add the 4 left-side relative placements -> coverage spec met!
    iter2_pairs = iter1_pairs + [
        ((3.45, 0.86), (3.27, 0.78)),  # dx=-0.18 (i=0), dy=-0.08 (j=0)
        ((3.45, 0.86), (3.39, 0.78)),  # dx=-0.06 (i=1), dy=-0.08 (j=0)
        ((3.45, 0.86), (3.27, 0.94)),  # dx=-0.18 (i=0), dy=+0.08 (j=1)
        ((3.45, 0.86), (3.39, 0.94)),  # dx=-0.06 (i=1), dy=+0.08 (j=1)
    ]
    ds2 = _write_house_dataset(tmp_path / "ds_iter2", iter2_pairs)
    store2, _ = ingest_dataset(ds2, tmp_path / "stores")
    res2 = verify_store(store2, [rel_spec])
    (rep2,) = res2.checks
    assert rep2.passed, format_check(rep2)
    assert json.loads(query(store2, q_uncovered, fmt="json")) == []


def test_combined_object_pose_and_relative_pose_have_no_shacl_collision(tmp_path: Path) -> None:
    # Spread both objects across all 2x2 absolute cells AND all 4x2 relative cells.
    pairs = [
        ((3.20, 0.78), (3.38, 0.72)),  # dx=+0.18, dy=-0.06
        ((3.20, 0.78), (3.26, 0.72)),  # dx=+0.06, dy=-0.06
        ((3.20, 0.94), (3.38, 1.00)),  # dx=+0.18, dy=+0.06
        ((3.20, 0.94), (3.26, 1.00)),  # dx=+0.06, dy=+0.06
        ((3.48, 0.78), (3.30, 0.72)),  # dx=-0.18, dy=-0.06
        ((3.48, 0.78), (3.42, 0.72)),  # dx=-0.06, dy=-0.06
        ((3.48, 0.94), (3.30, 1.00)),  # dx=-0.18, dy=+0.06
        ((3.48, 0.94), (3.42, 1.00)),  # dx=-0.06, dy=+0.06
    ]
    ds = _write_house_dataset(tmp_path / "ds_both", pairs)
    store, _ = ingest_dataset(ds, tmp_path / "stores")
    abs_spec = tmp_path / "object_pose.ttl"
    rel_spec = tmp_path / "relative_pose.ttl"
    abs_spec.write_text(ABS_SPEC, encoding="utf-8")
    rel_spec.write_text(REL_SPEC, encoding="utf-8")

    res = verify_store(store, [abs_spec, rel_spec])
    assert len(res.checks) == 2
    assert all(r.passed for r in res.checks), [format_check(r) for r in res.checks]


def test_relative_spec_errors_rejected(tmp_path: Path) -> None:
    ds = _write_house_dataset(tmp_path / "ds_err", [((3.25, 0.86), (3.40, 0.86))])
    store, _ = ingest_dataset(ds, tmp_path / "stores")

    # 1. Identical source and target object
    same_obj = REL_SPEC.replace('cp:name "green_block"', 'cp:name "red_block"')
    p1 = tmp_path / "same.ttl"
    p1.write_text(same_obj, encoding="utf-8")
    with pytest.raises(StoreError) as exc1:
        load_spec(store, p1)
    assert any("distinct" in e for e in exc1.value.errors)

    # 2. Swapped min/max bounds
    swapped = REL_SPEC.replace("cp:deltaXMin -0.24 ; cp:deltaXMax 0.24", "cp:deltaXMin 0.24 ; cp:deltaXMax -0.24")
    p2 = tmp_path / "swapped.ttl"
    p2.write_text(swapped, encoding="utf-8")
    with pytest.raises(StoreError) as exc2:
        load_spec(store, p2)
    assert any("empty" in e for e in exc2.value.errors)
