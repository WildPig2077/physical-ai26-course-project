"""Synthetic T039 checks. No dataset, model, or simulator required."""

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.analysis import toy_blocks_metrics as metrics
from scripts.analysis.toy_blocks_metrics import INTEGRAL, OBJECTS, RMS, TIME, evaluate


def batch(*rows, planned=None):
    return {"planned": len(rows) if planned is None else planned, "attempts": list(rows)}


def attempt(i=0, status="succeeded", *, steps=6, dt=0.25, jerk=2.0, run="candidate"):
    # q = j*t³/6, v = j*t²/2. Both finite difference estimates give j exactly.
    start = 10
    row = dict(
        run_id=run,
        round_id=i // 2,
        env_id=i % 2,
        case_id=f"case-{i // 2}",
        repeat_id=i % 2,
        attempt_status=status,
        start_step=start,
        end_step=start + steps + 1,
        step_dt_s=dt,
        instruction="Collect the blocks",
        physics_version="toy-v1",
        control_version="joint-v1",
        lighting={"dome": [1500, 6500]},
        reset={
            **{name: [float(k), 0.8, 0.1, 1, 0, 0, 0] + [0] * 6 for k, name in enumerate(OBJECTS)},
            "joint_pos": [0] * 9,
            "joint_vel": [0] * 9,
        },
    )
    if status == "succeeded":
        row["first_success_step"] = start + steps
        row["trace"] = [
            {
                "step": start + k,
                "sim_time_s": (start + k) * dt,
                "joint_pos": [jerk * (k * dt) ** 3 / 6] * 7,
                "joint_vel": [jerk * (k * dt) ** 2 / 2] * 7,
            }
            for k in range(steps + 1)
        ]
    return row


def test_denominators_count_attempts_not_demonstrations():
    a = attempt()
    a.update(sm_result=False, release_stable=False, end_reason="manual", included=False)
    rows = [a, attempt(1, "failed"), attempt(2, "aborted"), attempt(3, "unknown"), attempt(4, "not_run")]
    r = evaluate(batch(*rows, planned=6))["a"]
    assert [r[k] for k in ("R", "S", "F", "A", "N", "missing", "unlogged")] == [6, 1, 1, 1, 2, 3, 1]
    assert r["success_rate"] == 1 / 2
    assert r["public_formula_rate"] == 1 / 6
    assert r["metrics"][TIME] == {"n": 1, "median": 1.5}
    assert r["attempts"][3]["missing_reasons"]["result"] == "unknown"
    assert all(r["attempts"][1][metric] is None for metric in metrics.METRICS)


def test_zero_denominators_and_no_valid_pairs():
    report = evaluate(batch(), batch(attempt(status="aborted")))
    assert report["a"]["success_rate"] is report["a"]["public_formula_rate"] is None
    assert report["b"]["success_rate"] is None and report["b"]["public_formula_rate"] == 0
    assert report["paired"]["P"] == 0 and report["paired"]["success_delta_pp"] is None
    assert report["b"]["attempts"][0]["unpaired"] == "no S/F result"
    for key in metrics.METRICS:
        assert report["paired"]["deltas"][key] == {"n": 0, "median": None}


def test_per_environment_first_success_includes_waiting_and_ignores_tail():
    a = attempt(0, steps=6)
    a["trace"].append({"step": 0, "reset": True, "joint_vel": [999] * 7})
    a.update(end_reason="manual", public_geometry=False)
    b = attempt(1, steps=12)
    r = evaluate(batch(a, b))["a"]
    assert [x[TIME] for x in r["attempts"]] == [1.5, 3]
    assert r["metrics"][TIME]["median"] == 2.25
    assert r["attempts"][0][RMS] == pytest.approx(2)
    assert r["attempts"][0][INTEGRAL] == pytest.approx(2)
    assert r["attempts"][1][INTEGRAL] == pytest.approx(5)


def test_deadline_and_inconsistent_status():
    a = attempt(steps=60, dt=1)
    a["end_reason"] = "timeout"
    assert evaluate(batch(a))["a"]["metrics"][TIME]["median"] == 60
    late = attempt(1, "failed")
    late.update(end_reason="timeout", public_geometry=True)
    assert evaluate(batch(late))["a"]["F"] == 1
    with pytest.raises(ValueError, match="60 s"):
        evaluate(batch(attempt(steps=61, dt=1)))
    with pytest.raises(ValueError, match="outside"):
        evaluate(batch(dict(a, end_step=15)))
    with pytest.raises(ValueError, match="first_success_step"):
        evaluate(batch(dict(a, attempt_status="failed")))


@pytest.mark.parametrize("dt", [0.25, 1 / 60])
@pytest.mark.parametrize("jerk", [0, -3])
def test_seven_axis_units_and_dt(dt, jerk):
    a = attempt(steps=10, dt=dt, jerk=jerk)
    for s in a["trace"]:
        # Only J7 changes. The other six still contribute to the denominator.
        s["joint_pos"][:6] = [0] * 6
        s["joint_vel"][:6] = [0] * 6
    r = evaluate(batch(a))["a"]["attempts"][0]
    assert r[RMS] == pytest.approx(abs(jerk) / math.sqrt(7))
    assert r[INTEGRAL] == pytest.approx(8 * dt * abs(jerk) / math.sqrt(7))


@pytest.mark.parametrize("speed", [0, 1])
def test_stationary_or_constant_velocity_then_stop(speed):
    a = attempt(steps=4, dt=1)
    for k, s in enumerate(a["trace"]):
        s.update(joint_pos=[k * speed] * 7, joint_vel=[speed] * 7)
    r = evaluate(batch(a))["a"]["attempts"][0]
    assert r[RMS] == r[INTEGRAL] == 0
    a["trace"][-1].update(joint_pos=[3 * speed] * 7, joint_vel=[0] * 7)
    r = evaluate(batch(a))["a"]["attempts"][0]
    assert r[RMS] == pytest.approx(speed / math.sqrt(3))
    assert r[INTEGRAL] == speed


@pytest.mark.parametrize(
    "damage",
    [
        {"step": 40},
        {"reset": True},
        {"env_id": 1},
        {"round_id": 1},
        {"sim_time_s": 0.1},
        {"sim_time_s": None},
    ],
)
def test_bad_trace_cannot_change_time_or_success(damage):
    a = attempt()
    a["trace"][2].update(damage)
    r = evaluate(batch(a))["a"]["attempts"][0]
    assert r["result"] == "S" and r[TIME] == 1.5
    assert r[RMS] is r[INTEGRAL] is None
    assert set(r["missing_reasons"]) == {RMS, INTEGRAL}


def test_missing_measurements_exclude_only_that_metric():
    a = [attempt(i) for i in range(6)]
    b = [attempt(i, run="teacher") for i in range(6)]
    del a[0]["first_success_step"]
    a[1]["trace"][-1]["joint_vel"] = None
    a[2]["trace"][0]["joint_pos"] = [0] * 8
    a[3]["trace"].pop()
    a[4]["trace"][1]["joint_pos"][2] = float("nan")
    del a[5]["trace"]
    r = evaluate(batch(*a), batch(*b))
    assert r["a"]["S"] == r["paired"]["SS"] == 6
    assert r["paired"]["deltas"][TIME] == {"n": 5, "median": 0}
    assert r["paired"]["deltas"][RMS] == {"n": 2, "median": 0}
    assert r["paired"]["deltas"][INTEGRAL] == {"n": 1, "median": 0}
    assert "joint_vel" in r["a"]["attempts"][1]["missing_reasons"][RMS]
    json.dumps(r, allow_nan=False)


def test_short_trace_and_zero_time():
    r = evaluate(batch(attempt(steps=0), attempt(1, steps=2)))["a"]["attempts"]
    assert r[0][TIME] == 0 and r[0][RMS] is r[0][INTEGRAL] is None
    assert r[1][RMS] == pytest.approx(2) and r[1][INTEGRAL] is None


@pytest.mark.parametrize("dt", [None, 0, -1, float("inf")])
def test_invalid_step_size_preserves_result_but_cannot_confirm_common_clock(dt):
    a = dict(attempt(), step_dt_s=dt)
    r = evaluate(batch(a), batch(attempt()))
    assert r["a"]["S"] == 1 and r["paired"]["P"] == 0
    assert all(r["a"]["metrics"][k]["n"] == 0 for k in metrics.METRICS)
    assert "step_dt_s" in r["a"]["attempts"][0]["unpaired"]


def test_only_success_on_one_side_has_no_paired_time_or_jerk():
    r = evaluate(batch(attempt()), batch(attempt(status="failed")))
    assert r["paired"]["P"] == 1 and r["paired"]["success_delta_pp"] == 100
    for key in metrics.METRICS:
        assert r["a"]["metrics"][key]["n"] == 1
        assert r["paired"]["deltas"][key] == {"n": 0, "median": None}


def test_pair_by_case_and_repeat_including_ties_and_shuffled_input():
    a = batch(attempt(0), attempt(1), attempt(2, "failed"), attempt(3, "failed"), attempt(4))
    b = batch(attempt(4, "failed"), attempt(3, "failed"), attempt(2), attempt(1, "failed"), attempt(0))
    r = evaluate(a, b)["paired"]
    assert [r[k] for k in ("P", "SS", "SF", "FS", "FF")] == [5, 1, 2, 1, 1]
    assert r["success_delta_pp"] == 20
    assert r["deltas"][TIME] == {"n": 1, "median": 0}
    assert evaluate(b, a)["paired"]["success_delta_pp"] == -20


def test_subtract_within_pairs_then_take_median_for_each_metric():
    a = batch(*[attempt(i, steps=n, dt=1, jerk=j) for i, (n, j) in enumerate([(4, 1), (5, 4), (14, 9)])])
    b = batch(*[attempt(i, steps=n, dt=1, jerk=j) for i, (n, j) in enumerate([(6, 4), (12, 9), (4, 1)])])
    r = evaluate(a, b)
    assert r["a"]["metrics"][TIME]["median"] - r["b"]["metrics"][TIME]["median"] == -1
    assert r["paired"]["deltas"][TIME] == {"n": 3, "median": -2}
    assert r["paired"]["deltas"][RMS]["median"] == pytest.approx(-3)
    assert r["paired"]["deltas"][INTEGRAL]["median"] == pytest.approx(-14)


@pytest.mark.parametrize(
    "field",
    [
        "instruction",
        "physics_version",
        "control_version",
        "lighting",
        "step_dt_s",
        "joint_pos",
        "joint_vel",
        *OBJECTS,
    ],
)
def test_same_key_is_insufficient(field):
    a, b = attempt(), attempt()
    if field in a["reset"]:
        b["reset"][field][0] += 0.001
    elif field == "lighting":
        b["lighting"]["dome"][0] += 1
    elif field == "step_dt_s":
        b["step_dt_s"] = 0.2
    else:
        b[field] += " v2"
    r = evaluate(batch(a), batch(b))
    assert r["a"]["S"] == r["b"]["S"] == 1
    assert r["paired"]["P"] == 0
    assert field in r["a"]["attempts"][0]["unpaired"]


def test_position_tolerance_does_not_relax_orientation_or_velocity_checks():
    a, b = attempt(), attempt()
    obj = b["reset"]["storage_box"]
    obj[1] += 0.001
    obj[3] = -1  # q and -q denote the same rotation
    assert evaluate(batch(a), batch(b), position_atol_m=0.002)["paired"]["P"] == 1
    obj[7] = 1e-8
    assert evaluate(batch(a), batch(b), position_atol_m=0.002)["paired"]["P"] == 0
    obj[7] = 0
    obj[3:7] = [0, 1, 0, 0]
    assert evaluate(batch(a), batch(b), position_atol_m=0.002)["paired"]["P"] == 0
    with pytest.raises(ValueError, match="tolerance"):
        evaluate(batch(a), batch(b), position_atol_m=-1)


def test_ambiguous_or_absent_evidence_keeps_single_batch_results():
    a = [attempt(i) for i in range(6)]
    a[1]["repeat_id"] = 0
    del a[2]["case_id"]
    del a[3]["reset"]
    del a[4]["lighting"]
    r = evaluate(batch(*a), batch(*[attempt(i) for i in range(5)]))
    assert r["a"]["S"] == 6 and r["b"]["S"] == 5
    assert r["paired"]["unpaired_a"] == 6 and r["paired"]["unpaired_b"] == 5
    assert r["paired"]["P"] == 0
    assert all(x["unpaired"] for side in ("a", "b") for x in r[side]["attempts"])
    assert "ambiguous" in r["a"]["attempts"][0]["unpaired"]


def test_invalid_batch_cannot_inflate_counts():
    with pytest.raises(ValueError, match="Duplicate"):
        evaluate(batch(attempt(), attempt()))
    with pytest.raises(ValueError, match="planned"):
        evaluate(batch(attempt(), planned=0))
    with pytest.raises(ValueError, match="attempt_status"):
        evaluate(batch(attempt(status="typo")))


def test_episode_cannot_hide_conflicting_results_for_one_recorded_attempt():
    success = dict(attempt(1), episode=0)
    failure = dict(attempt(1, "failed"), episode=1)
    with pytest.raises(ValueError, match="episode and round_id"):
        evaluate(batch(success, failure))


@pytest.mark.parametrize(("episode", "round_id"), [(None, 0), (0, None)])
def test_unused_identifier_must_be_omitted(episode, round_id):
    with pytest.raises(ValueError, match="episode and round_id"):
        evaluate(batch(dict(attempt(), episode=episode, round_id=round_id)))


def test_rollout_episode_is_unique_across_environments_in_a_run():
    row = dict(run_id="student", episode=0, env_id=0, attempt_status="failed")
    with pytest.raises(ValueError, match="Duplicate"):
        evaluate(batch(row, dict(row, env_id=1)))
    with pytest.raises(ValueError, match="same run_id"):
        evaluate(batch(row, attempt(run="student")))
    assert evaluate(batch(row, attempt(run="teacher")))["a"]["N"] == 2


def example_batches():
    """Eight synthetic slots per side, including a missing speed and a shifted box."""
    a = [attempt(i, run="student") for i in range(8)]
    b = [attempt(i, run="teacher") for i in range(8)]
    a[1] = attempt(1, steps=8, jerk=1, run="student")
    a[1]["trace"][-1]["joint_vel"] = None
    a[1]["missing_reasons"] = "no velocity at first success"
    b[0] = attempt(0, steps=8, jerk=3, run="teacher")
    b[1] = attempt(1, steps=6, jerk=1, run="teacher")
    for i in (3, 5):
        a[i] = attempt(i, "failed", run="student")
    for i in (2, 4, 5):
        b[i] = attempt(i, "failed", run="teacher")
    a[6] = attempt(6, "aborted", run="student")
    b[6] = attempt(6, "unknown", run="teacher")
    a[7]["reset"]["storage_box"][1] += 0.03
    for i, row in enumerate(a):
        del row["round_id"]
        row["episode"] = i
    return batch(*a), batch(*b)


def test_cli_with_teacher_and_rollout_keys(tmp_path):
    paths = [tmp_path / "student.json", tmp_path / "teacher.json"]
    for path, data in zip(paths, example_batches()):
        path.write_text(json.dumps(data), encoding="utf-8")
    out = subprocess.check_output([sys.executable, Path(metrics.__file__), *paths], text=True)
    r = json.loads(out)
    assert r["a"]["attempts"][0]["attempt_key"] == ["student", 0]
    assert r["a"]["attempts"][1]["source_missing_reasons"] == "no velocity at first success"
    assert r["a"]["success_rate"] == 5 / 7 and r["a"]["public_formula_rate"] == 5 / 8
    assert r["b"]["success_rate"] == 4 / 7 and r["b"]["public_formula_rate"] == 4 / 8
    p = r["paired"]
    assert [p[k] for k in ("P", "SS", "SF", "FS", "FF")] == [6, 2, 2, 1, 1]
    assert p["success_delta_pp"] == pytest.approx(100 / 6)
    assert p["deltas"][TIME] == {"n": 2, "median": 0}
    assert p["deltas"][RMS] == {"n": 1, "median": pytest.approx(-1)}
    assert p["deltas"][INTEGRAL] == {"n": 2, "median": pytest.approx(-1)}
