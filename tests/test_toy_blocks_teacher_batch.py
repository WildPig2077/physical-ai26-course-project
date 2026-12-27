"""Isolated T004 CSV, scene and T040 clock conversion. No simulator or T039 checkout required."""

import csv
import json
from pathlib import Path
import runpy

import pytest

ROOT = Path(__file__).resolve().parents[1]
convert = runpy.run_path(str(ROOT / "scripts/analysis/toy_blocks_teacher_batch.py"))["convert"]
Clock = runpy.run_path(str(ROOT / "packages/simulator/src/simulator/utils/toy_blocks_clock.py"))[
    "AttemptClock"
]


def batch(path, **changes):
    meta = dict(schema="attempt-record/v1", run_id="t", step_dt_s=1 / 60, num_envs=2, started_round_count=1)
    (path / "batch.json").write_text(json.dumps(meta))
    pose = dict(pos=[3, 0.8, 0.4], rot=[0.707, 0, 0, 0.707])
    states = dict(**pose, linear_velocity_m_s=[0, 0, 0], angular_velocity_rad_s=[0, 0, 0])
    scenes, rows = [], []
    for env in (0, 1):
        key = dict(run_id="t", round_id=0, env_id=env, scene_ref=str(env))
        obs = dict(
            step=0,
            storage_box=pose,
            objects={n + "_block": states for n in ("green", "red", "blue")},
            robot=dict(joint_pos=[env] * 9, joint_vel=[0] * 9),
            lighting={"lamp": [1, 2]},
            instruction="pick",
        )
        scenes.append(dict(**key, reset=obs))
        row = dict(
            **key,
            attempt_status="unknown",
            start_step=0,
            end_step=3601,
            first_success_step="",
            sm_result="True",
            saved_episode_index=env,
            included="True",
            missing_reasons="{}",
        )
        if not env:
            row.update(changes)
        rows.append(row)
    (path / "scenes.jsonl").write_text("".join(json.dumps(s) + "\n" for s in reversed(scenes)))
    with (path / "attempts.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    return path


def measurement(env=0, step=3600):
    clock = Clock(1 / 60)
    for k in range(1, 3602):
        clock.observe(k, k == step)
    return dict(run_id="t", round_id=0, env_id=env, **clock.finish(3601))


def test_never_infer_outcome_from_export_or_final_mask(tmp_path):
    result = convert(batch(tmp_path), planned=4)
    assert result["planned"] == 4 and len(result["attempts"]) == 2
    for env, r in enumerate(result["attempts"]):
        assert r["attempt_status"] == "unknown" and "episode" not in r
        assert r["reset"]["joint_pos"] == [env] * 9 and r["reset"]["storage_box"] is None
        assert r["reset"]["green_block"][3:7] == pytest.approx([2**-0.5, 0, 0, 2**-0.5])
        assert "trace" in r["missing_reasons"] and "storage_box" in r["missing_reasons"]


@pytest.mark.parametrize("status", ["success", "failed"])
def test_legacy_mask_is_not_a_clock(tmp_path, status):
    reason = json.dumps({"first_success_step": "not_measured_by_attempt_tracking"})
    src = batch(tmp_path, attempt_status=status, missing_reasons=reason)
    assert convert(src, planned=2)["attempts"][0]["attempt_status"] == "unknown"


def test_clock_and_external_box_by_key(tmp_path):
    src = batch(
        tmp_path, attempt_status="aborted", sm_result="False", saved_episode_index="", included="False"
    )
    hit = measurement()
    state = [3, 0.8, 0.4, 0.707, 0, 0, 0.707, 0, 0.1, 0, 0, 0, 0.2]
    hit.update(case_id="first", repeat_id=0, reset={"storage_box": state}, trace=[{"step": 0}])
    a, b = convert(src, planned=2, evidence=[measurement(1, 3601), hit])["attempts"]
    assert a["attempt_status"] == "succeeded" and a["first_success_step"] == 3600
    assert a["reset"]["storage_box"][7:] == state[7:] and a["repeat_id"] == 0
    assert a["trace"] == hit["trace"] and state[3] == 0.707
    assert b["attempt_status"] == "failed" and b["first_success_step"] is None


def test_missing_earlier_event_preserves_confirmed_success_not_time(tmp_path):
    clock = Clock(1 / 60)
    clock.observe(3, True)
    extra = dict(run_id="t", round_id=0, env_id=0, **clock.finish(3601))
    r = convert(batch(tmp_path), planned=2, evidence=[extra])["attempts"][0]
    assert r["attempt_status"] == "succeeded" and r["first_success_step"] is None
    assert "first_success_step" in r["missing_reasons"]


@pytest.mark.parametrize(
    "change",
    [
        {"env_id": "00"},
        {"env_id": 2},
        {"round_id": 1},
        {"episode": 1},
        {"step_dt_s": 0.1},
        {"first_success_step": 3601},
        {"end_step": 5000},
        {"reset": {"storage_box": [0] * 13}},
    ],
)
def test_reject_invalid_external_measurements(tmp_path, change):
    with pytest.raises(ValueError):
        convert(batch(tmp_path), planned=2, evidence=[{**measurement(), **change}])


def test_reject_duplicate_or_incomplete_evidence_keys(tmp_path):
    src = batch(tmp_path)
    with pytest.raises(ValueError, match="Incomplete clock"):
        convert(src, planned=2, evidence=[dict(run_id="t", round_id=0, env_id=0, attempt_status="failed")])
    with pytest.raises(ValueError, match="Duplicate"):
        convert(src, planned=2, evidence=[measurement(), measurement()])
    with pytest.raises(ValueError, match="Too many"):
        convert(src, planned=1)
    with pytest.raises(ValueError, match="Mismatched scene"):
        convert(batch(tmp_path, scene_ref="1"), planned=2)


def test_reject_wrong_round_even_with_correct_row_count(tmp_path):
    src = batch(tmp_path)
    scenes = src / "scenes.jsonl"
    scenes.write_text(scenes.read_text().replace('"round_id": 0', '"round_id": 1'))
    rows = src / "attempts.csv"
    rows.write_text(rows.read_text().replace("t,0,", "t,1,"))
    with pytest.raises(ValueError, match="started rounds"):
        convert(src, planned=2)


def test_explicit_success_cannot_be_overwritten(tmp_path):
    src = batch(tmp_path, attempt_status="success", first_success_step=4, sm_result="False")
    row = convert(src, planned=2)["attempts"][0]
    assert row["attempt_status"] == "succeeded" and row["first_success_step"] == 4
    with pytest.raises(ValueError, match="Conflicting measured outcomes"):
        convert(src, planned=2, evidence=[measurement(step=3601)])


def test_no_cross_environment_scene_alias(tmp_path):
    src = batch(tmp_path)
    scenes = src / "scenes.jsonl"
    scenes.write_text(scenes.read_text().replace('"scene_ref": "0"', '"scene_ref": "1"'))
    with pytest.raises(ValueError, match="Duplicate scene"):
        convert(src, planned=2)
