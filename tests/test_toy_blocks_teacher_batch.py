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


@pytest.mark.parametrize("status", ["failed", "aborted", "unknown", "not_run"])
@pytest.mark.parametrize("with_evidence", [False, True])
def test_external_hit_cannot_mask_contradictory_source(tmp_path, status, with_evidence):
    # PR #44 case 2: the raw outcome and a recorded step 8 hit contradict one another.
    src = batch(tmp_path, attempt_status=status, first_success_step=8, end_step=9)
    side = [{**measurement(step=8), "end_step": 9}] if with_evidence else []
    with pytest.raises(ValueError, match="first_success_step"):
        convert(src, planned=2, evidence=side)


@pytest.mark.parametrize("field", ["joint_pos", "joint_vel", "green_block", "red_block", "blue_block"])
def test_matching_attempt_key_cannot_mask_different_reset(tmp_path, field):
    changed = [0] * 9 if field.startswith("joint") else [3, 0.8, 0.4, 0.707, 0, 0, 0.707] + [0] * 6
    changed[0] += 0.01
    with pytest.raises(ValueError, match=field):
        convert(batch(tmp_path), planned=2, evidence=[dict(measurement(), reset={field: changed})])


def test_matching_rotation_sign_and_missing_block_are_not_conflicts(tmp_path):
    src = batch(tmp_path)
    side = dict(measurement(), reset={"green_block": [3, 0.8, 0.4, -0.707, 0, 0, -0.707] + [0] * 6})
    assert convert(src, planned=2, evidence=[side])["attempts"][0]["reset"]["green_block"] is not None
    scenes = src / "scenes.jsonl"
    rows = [json.loads(line) for line in scenes.read_text().splitlines()]
    for row in rows:
        del row["reset"]["objects"]["green_block"]["linear_velocity_m_s"]
    scenes.write_text("".join(json.dumps(row) + "\n" for row in rows))
    result = convert(src, planned=2, evidence=[side])["attempts"][0]
    assert result["attempt_status"] == "succeeded" and result["reset"]["green_block"] is None


def test_saved_frame_offset_does_not_shift_attempt_or_jerk_window(tmp_path):
    from scripts.analysis.toy_blocks_metrics import INTEGRAL, RMS, TIME, evaluate

    hit = measurement(step=4)
    # The first hit precedes the first saved frame in the original five-step skip.
    hit.update(
        case_id="fixed",
        repeat_id=0,
        physics_version="scene",
        control_version="control",
        reset={"storage_box": [3, 0.8, 0.4, 0.707, 0, 0, 0.707] + [0] * 6},
        trace=[
            dict(step=i, sim_time_s=i / 60, joint_vel=[i**2] * 7, joint_pos=[i**3] * 7)
            for i in range(5)
        ] + [dict(step=5, reset=True)],
    )
    converted = []
    for skip in (5, 0):
        src = batch(tmp_path, first_frame_step=1 + skip, valid_frame_count=3601 - skip)
        converted.append(convert(src, planned=2, evidence=[hit]))
    assert converted[0] == converted[1]
    row = converted[0]["attempts"][0]
    student = {k: v for k, v in row.items() if k not in ("round_id", "env_id")}
    student.update(run_id="rollout", episode=0, end_step=4, trace=hit["trace"][:5])
    report = evaluate(converted[0], dict(planned=1, attempts=[student]))
    scored = report["a"]["attempts"][0]
    assert scored[TIME] == pytest.approx(4 / 60)
    assert scored[RMS] == pytest.approx(2 * 60**2)
    assert scored[INTEGRAL] == pytest.approx(2 * 6 * 60**2)
    assert report["paired"]["SS"] == 1
    assert all(metric["median"] == 0 for metric in report["paired"]["deltas"].values())


@pytest.mark.parametrize(
    ("reason", "write", "status", "first", "result"),
    [
        ("operator_save", "written", "unknown", "", "missing"),
        ("operator_save", "written", "failed", "", "F"),
        ("operator_discard", "discarded", "aborted", "", "A"),
        ("operator_discard", "discarded", "success", 3, "S"),
        ("application_closed", "discarded", "aborted", "", "A"),
    ],
)
def test_operator_decision_is_separate_from_result(tmp_path, reason, write, status, first, result):
    from scripts.analysis.toy_blocks_metrics import TIME, evaluate

    src = batch(
        tmp_path,
        end_step=10,
        end_reason=reason,
        write_status=write,
        attempt_status=status,
        first_success_step=first,
    )
    converted = convert(src, planned=2)
    assert converted["attempts"][0]["end_reason"] == reason
    record = evaluate(converted)["a"]["attempts"][0]
    assert record["result"] == result
    assert record[TIME] == (first / 60 if first else None)


@pytest.mark.parametrize(
    ("status", "first", "expected", "seconds"),
    [("unknown", "", "missing", None), ("success", "", "S", None), ("success", "4", "S", 4 / 60)],
)
def test_missing_trace_or_pair_key_does_not_invent_metrics(tmp_path, status, first, expected, seconds):
    from scripts.analysis.toy_blocks_metrics import INTEGRAL, RMS, TIME, evaluate

    src = batch(
        tmp_path,
        attempt_status=status,
        first_success_step=first,
        public_geometry="True",
        end_step=10,
        sm_result_step=10,
        write_status="written",
    )
    data = convert(src, planned=2)
    report = evaluate(data, data)
    score = report["a"]["attempts"][0]
    assert (score["result"], score[TIME]) == (expected, seconds)
    assert score[INTEGRAL] is score[RMS] is None
    assert report["paired"]["P"] == 0 and "case_id" in score["unpaired"]


@pytest.mark.parametrize(
    ("changes", "external", "field"),
    [
        (dict(attempt_status="success", first_success_step=0), {}, "first_success_step"),
        (dict(attempt_status="success", first_success_step=1), {}, "first_success_step"),
        (dict(attempt_status="success", first_success_step="bad"), {}, "first_success_step"),
        (dict(attempt_status="failed", first_success_step=3601), {}, "first_success_step"),
        (dict(attempt_status="failed"), {}, "attempt_status"),
        (dict(attempt_status="bad_label"), {}, "attempt_status"),
        ({}, {"end_step": 3600}, "end_step"),
        ({}, {"step_dt_s": 1 / 30}, "step_dt_s"),
        ({}, {"reset": {"storage_box": [0] * 13}}, "storage_box"),
    ],
)
def test_diagnostics_identify_attempt_and_field(tmp_path, changes, external, field):
    with pytest.raises(ValueError) as exc:
        convert(batch(tmp_path, **changes), planned=2, evidence=[{**measurement(), **external}])
    assert "('t', 0, 0)" in str(exc.value) and field in str(exc.value)


def test_check_physics_coverage_separately_from_control_ticks(tmp_path):
    src = batch(tmp_path)
    meta = src / "batch.json"
    meta.write_text(json.dumps(dict(json.loads(meta.read_text()), physics_dt_s=1 / 120)))
    hit = dict(measurement(), physics_dt_s=1 / 120, physics_steps_per_control=2)
    row = convert(src, planned=2, evidence=[hit])["attempts"][0]
    assert row["physics_steps_per_control"] == 2 and row["first_success_step"] == 3600
    partial = dict(hit, physics_dt_s=None)
    assert convert(src, planned=2, evidence=[partial])["attempts"][0] == row
    for field, value in (
        ("physics_dt_s", 1 / 60),
        ("physics_steps_per_control", 1),
        ("physics_steps_per_control", 2.0),
    ):
        with pytest.raises(ValueError, match=field):
            convert(src, planned=2, evidence=[{**hit, field: value}])


def test_terminal_upper_bound_cannot_become_a_first_hit(tmp_path):
    src = batch(
        tmp_path,
        attempt_status="unknown",
        sm_result_step=10,
        end_step=10,
        public_geometry="True",
        inclusion_reason="terminal_geometry_upper_bound",
        missing_reasons=json.dumps({"first_success_step": "not_measured_by_attempt_tracking"}),
    )
    row = convert(src, planned=2)["attempts"][0]
    assert row["attempt_status"] == "unknown" and row["first_success_step"] is None


def test_pending_reset_and_interruption_conventions_are_visible(tmp_path):
    src = batch(tmp_path, attempt_status="success", first_success_step=0)
    with pytest.warns(UserWarning, match=r"\('t', 0, 0\).*first_success_step=0"):
        assert convert(src, planned=2)["attempts"][0]["first_success_step"] == 0
    src = batch(tmp_path, attempt_status="aborted", end_reason="application_closed")
    with pytest.warns(UserWarning, match=r"\('t', 0, 0\).*attempt_status.*aborted.*failed"):
        row = convert(src, planned=2, evidence=[measurement(step=3601)])["attempts"][0]
    assert row["attempt_status"] == "failed" and row["end_reason"] == "application_closed"
