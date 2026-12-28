"""Host-side coverage for T004 attempt bookkeeping."""

import csv
import importlib.util
import json
from pathlib import Path

import pytest

source = Path(__file__).resolve().parents[1] / "packages/simulator/src/simulator/utils/attempt_log.py"
spec = importlib.util.spec_from_file_location("attempt_log", source)
attempt_log = importlib.util.module_from_spec(spec)
spec.loader.exec_module(attempt_log)


def test_each_attempt_retains_its_own_scene_result_and_index(tmp_path):
    log = attempt_log.AttemptLog(tmp_path / "test-run", {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    for round_id, winner in enumerate((1, 0)):
        log.start_round([{"step": 0, "xy": [0, 0]}, {"step": 0, "xy": [1, 1]}])
        for env_id in range(2):
            log.frame(env_id, 6, {"step": 6, "xy": [env_id, 0.2]})
            log.frame(env_id, 7)
            success = env_id == winner
            log.finish(
                env_id, 7, status="success" if success else "failed",
                reason="completed", result=success, first_success_step=7 if success else None,
            )
            if success:
                log.export(env_id, "written", "saved", round_id + 4)
            else:
                log.export(env_id, "discarded", "end_judgement_not_successful")

    with pytest.raises(ValueError, match="requires a reason"):
        log.set_inclusion(0, 1, True, " ")
    log.set_inclusion(0, 1, True, "passed_quality_review")
    with pytest.raises(ValueError, match="confirmed successful"):
        log.set_inclusion(0, 0, True, "invalid")
    with (log.directory / "attempts.csv").open(newline="") as file:
        rows = list(csv.DictReader(file))
    assert [(r["round_id"], r["env_id"], r["saved_episode_index"]) for r in rows] == [
        ("0", "0", ""), ("0", "1", "4"), ("1", "0", "5"), ("1", "1", ""),
    ]
    assert [r["included"] for r in rows] == ["False", "True", "", "False"]
    scenes = [json.loads(line) for line in (log.directory / "scenes.jsonl").read_text().splitlines()]
    assert scenes[1]["reset"] == {"step": 0, "xy": [1, 1]}
    assert scenes[1]["first_frame"] == {"step": 6, "xy": [1, 0.2]}
    assert scenes[1]["scene_ref"] == rows[1]["scene_ref"]


def test_interruption_and_duplicate_operations_are_traceable(tmp_path):
    log = attempt_log.AttemptLog(tmp_path / "test-run", {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    log.start_round([{"step": 0}, {"step": 0}])
    assert "running" in (log.directory / "attempts.csv").read_text()
    with pytest.raises(FileExistsError):
        attempt_log.AttemptLog(log.directory, {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    with pytest.raises(ValueError, match="unfinished"):
        log.start_round([{"step": 0}])

    log.finish(0, 3, status="aborted", reason="manual_stop")
    log.finish(1, 3, status="unknown", reason="completed", judgement_error="observer error")
    with pytest.raises(ValueError, match="already ended"):
        log.finish(0, 4, status="success", reason="completed")
    log.export(0, "no_frames", "manual_stop")
    with pytest.raises(ValueError, match="already has an export result"):
        log.export(0, "discarded", "manual_stop")
    log.export(1, "no_frames", "no_valid_frames")
    with (log.directory / "attempts.csv").open(newline="") as file:
        stopped, unknown = csv.DictReader(file)
    assert stopped["valid_frame_count"] == "0"
    assert stopped["sm_result"] == unknown["sm_result"] == ""
    assert json.loads(stopped["missing_reasons"])["sm_result"] == "not_run"
    assert json.loads(unknown["missing_reasons"])["sm_result"] == "judgement_error: observer error"



def test_shared_stop_and_failed_finalize_keep_judgement(tmp_path):
    log = attempt_log.AttemptLog(tmp_path / "test-run", {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    log.start_round([{"step": 0}, {"step": 0}, {"step": 0}])
    log.frame(2, 6, {"step": 6})
    log.finish_round(6, [False, False, True], {0}, stage=2)
    log.export(2, "written", "saved", 4)
    log.abort_unfinished_round(6, "exception during reset")
    log.finalize_failed("parquet close failed")
    dropped, interrupted, saved = log.current()
    assert (dropped["attempt_status"], dropped["end_reason"], dropped["sm_result"]) == (
        "unknown", "own_object_fell", False,
    )
    assert (interrupted["attempt_status"], interrupted["end_reason"], interrupted["sm_result"]) == (
        "aborted", "other_environment_fell", False,
    )
    assert dropped["last_stage"] == dropped["failure_stage"] == 2
    assert interrupted["last_stage"] == saved["last_stage"] == 2
    assert interrupted["failure_stage"] is saved["failure_stage"] is None
    assert saved["sm_result"] is True
    assert saved["attempt_status"] == "aborted"
    assert saved["write_status"] == "unconfirmed"
    assert saved["saved_episode_index"] is None
    assert "writer returned index 4" in saved["write_reason"]


def test_final_mask_preserves_unknown_first_success_and_allows_review_within_limit(tmp_path):
    log = attempt_log.AttemptLog(tmp_path / "test-run", {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    log.start_round([{"step": 0}, {"step": 0}])
    log.frame(0, 6, {"step": 6})
    log.finish_round(7, [True, False], set(), stage=0)
    log.export(0, "written", "saved", 0)
    log.export(1, "no_frames", "no_valid_frames")

    assert [row["attempt_status"] for row in log.current()] == ["unknown", "unknown"]
    assert [row["sm_result"] for row in log.current()] == [True, False]
    assert all(row["missing_reasons"]["attempt_status"] == "first_success_not_measured" for row in log.current())
    assert all(row["last_stage"] == 0 and row["failure_stage"] is None for row in log.current())
    log.set_inclusion(0, 0, True, "quality_passed")
    assert log.records[0, 0]["first_success_step"] is None
    assert log.records[0, 0]["included"] is True


def test_success_at_deadline_can_be_adopted_but_late_success_cannot(tmp_path):
    log = attempt_log.AttemptLog(tmp_path / "deadline", {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    log.start_round([{"step": 0}, {"step": 0}])
    log.frame(0, 6, {"step": 6})
    log.frame(1, 6, {"step": 6})
    log.finish(0, 3601, status="success", reason="completed", result=True, first_success_step=3600)
    with pytest.raises(ValueError, match="within 60 seconds"):
        log.finish(1, 3601, status="success", reason="completed", result=True, first_success_step=3601)
    log.finish(1, 3601, status="failed", reason="timeout", result=True, first_success_step=3601)
    for env_id in range(2):
        log.export(env_id, "written", "saved", env_id)
    log.set_inclusion(0, 0, True, "reviewed")
    with pytest.raises(ValueError, match="confirmed successful"):
        log.set_inclusion(0, 1, True, "reviewed")


@pytest.mark.parametrize("reason", ["awaiting_quality_review", "awaiting_readback", " awaiting_export "])
def test_pending_review_reason_cannot_adopt_a_saved_timely_success(tmp_path, reason):
    log = attempt_log.AttemptLog(tmp_path / "pending-review", {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    log.start_round([{"step": 0}])
    log.frame(0, 6, {"step": 6})
    log.finish(0, 3600, status="success", reason="completed", result=True, first_success_step=3600)
    log.export(0, "written", "saved", 0)
    with pytest.raises(ValueError, match="quality review"):
        log.set_inclusion(0, 0, True, reason)
    assert log.current()[0]["included"] is None
    assert log.current()[0]["inclusion_reason"] == "awaiting_quality_review"

    log.set_inclusion(0, 0, True, "passed_quality_review")
    assert log.current()[0]["included"] is True
    log.set_inclusion(0, 0, False, "quality_rejected")
    assert log.current()[0]["included"] is False


def test_teleop_operator_decision_and_geometry_remain_independent(tmp_path):
    log = attempt_log.AttemptLog(
        tmp_path / "teleop",
        {
            "dataset_ref": "local/blocks",
            "step_dt_s": 1 / 60,
            "end_judgement_source": "teleop_operator",
        },
    )
    log.start_round([{"step": 0}])
    log.frame(0, 6, {"step": 6})
    log.finish(
        0,
        6,
        status="failed",
        reason="operator_save",
        result=True,
        public_geometry=False,
    )
    log.export(0, "written", "saved", 0)
    rejected = log.current()[0]
    assert rejected["sm_result"] is True
    assert rejected["sm_result_source"] == "teleop_operator"
    assert rejected["public_geometry"] is False
    assert rejected["missing_reasons"]["first_success_step"] == "not_reached"
    assert rejected["included"] is None
    with pytest.raises(ValueError, match="confirmed successful"):
        log.set_inclusion(0, 0, True, "passed_quality_review")

    log.start_round([{"step": 0}])
    log.frame(0, 6, {"step": 6})
    log.finish(
        0,
        6,
        status="success",
        reason="operator_discard",
        result=False,
        first_success_step=6,
        public_geometry=True,
    )
    log.export(0, "discarded", "end_judgement_not_successful")
    discarded = log.current()[0]
    assert discarded["sm_result"] is False
    assert discarded["public_geometry"] is True
    assert discarded["first_success_step"] == 6
    assert discarded["included"] is False
    assert discarded["saved_episode_index"] is None


def test_state_machine_end_judgement_can_support_review_without_an_exact_first_step(tmp_path):
    log = attempt_log.AttemptLog(tmp_path / "terminal", {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    for round_id, step in enumerate((2430, 3601)):
        log.start_round([{"step": 0}])
        log.frame(0, 6, {"step": 6})
        log.finish_round(step, [True], set())
        log.export(0, "written", "saved", round_id)
    log.set_inclusion(0, 0, True, "quality_passed")
    assert log.records[0, 0]["first_success_step"] is None
    assert log.records[0, 0]["included"] is True
    with pytest.raises(ValueError, match="confirmed successful"):
        log.set_inclusion(1, 0, True, "quality_passed")


def test_measured_round_distinguishes_completion_from_parallel_abort(tmp_path):
    log = attempt_log.AttemptLog(tmp_path / "timed-round", {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    log.start_round([{"step": 0}] * 4)
    log.finish_round(100, [True, False, False, False], {1}, first_success_steps=[8, None, 10, None])
    records = log.current()
    assert [record["attempt_status"] for record in records] == ["success", "failed", "success", "aborted"]
    assert [record["first_success_step"] for record in records] == [8, None, 10, None]
    assert [record["public_geometry"] for record in records] == [True, False, False, False]
    assert records[2]["end_reason"] == "other_environment_fell"


def test_manual_stop_keeps_first_goal_without_saving_open_round(tmp_path):
    log = attempt_log.AttemptLog(tmp_path / "timed-stop", {"dataset_ref": "local/blocks", "step_dt_s": 1 / 60})
    log.start_round([{"step": 0}])
    log.frame(0, 6, {"step": 6})
    log.abort_unfinished_round(9, "manual_stop", first_success_steps=[8])
    record, = log.current()
    assert record["attempt_status"] == "success"
    assert record["first_success_step"] == 8
    assert record["sm_result"] is None
    assert record["write_status"] == "discarded"
