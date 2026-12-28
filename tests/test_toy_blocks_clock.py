"""Synthetic T040 cases. No task imports or simulator required."""

import runpy
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
AttemptClock = runpy.run_path(str(ROOT / "packages/simulator/src/simulator/utils/toy_blocks_clock.py"))[
    "AttemptClock"
]


def test_first_hit_persists_across_exit_reentry_and_manual_stop():
    clock = AttemptClock(1 / 60)
    for step, hit in enumerate((False, True, False, True, False), 1):
        clock.observe(step, hit)
    result = clock.finish(5, interrupted=True)
    assert result == {
        "start_step": 0,
        "first_success_step": 2,
        "end_step": 5,
        "step_dt_s": 1 / 60,
        "attempt_status": "succeeded",
        "missing_reasons": {},
    }


@pytest.mark.parametrize(("hz", "late"), [(60, False), (60, True), (30, False), (30, True)])
def test_timeout_boundary(hz, late):
    clock = AttemptClock(1 / hz)
    hit = 60 * hz + int(late)
    for step in range(1, hit + 1):
        clock.observe(step, step == hit)
    result = clock.finish(hit)
    assert result["attempt_status"] == ("failed" if late else "succeeded")
    assert result["first_success_step"] == (None if late else hit)


def test_concurrent_rounds_do_not_share_success_or_end_times():
    clocks = [AttemptClock(1 / 60) for _ in range(3)]
    for clock in clocks:
        clock.observe(1, False)
    clocks[0].observe(2, True)
    clocks[1].observe(2, False)
    clocks[2].observe(2, False)
    assert clocks[1].finish(2)["attempt_status"] == "failed"  # own fall
    assert clocks[2].finish(2, interrupted=True)["attempt_status"] == "aborted"  # peer stopped
    clocks[0].observe(3, False)
    assert clocks[0].finish(3, interrupted=True)["first_success_step"] == 2
    restart = AttemptClock(1 / 60)
    restart.observe(1, True)
    assert restart.finish(1)["first_success_step"] == 1


@pytest.mark.parametrize(
    ("ticks", "end", "status", "first"),
    [
        ([], 0, "unknown", None),
        ([(1, None), (2, False)], 2, "unknown", None),
        ([(1, False)], 2, "unknown", None),
        ([(1, False), (3, False)], 3, "unknown", None),
        ([(1, False), (3, True)], 3, "succeeded", None),
        ([(1, None), (2, True)], 2, "succeeded", None),
        ([(1, True), (3, None)], 4, "succeeded", 1),
    ],
)
def test_missing_ticks_preserve_known_results(ticks, end, status, first):
    clock = AttemptClock(1 / 60)
    for tick in ticks:
        clock.observe(*tick)
    result = clock.finish(end)
    assert (result["attempt_status"], result["first_success_step"]) == (status, first)
    assert bool(result["missing_reasons"]) == (first is None)


def test_timeout_before_interruption_and_unobserved_late_steps():
    clock = AttemptClock(1 / 60)
    for step in range(1, 3601):
        clock.observe(step, False)
    assert clock.finish(3601, interrupted=True)["attempt_status"] == "failed"


def test_reset_is_not_a_post_action_observation():
    clock = AttemptClock(1 / 60)
    with pytest.raises(ValueError, match="increasing"):
        clock.observe(0, True)
    assert clock.finish(0, interrupted=True)["attempt_status"] == "aborted"


@pytest.mark.parametrize(
    ("end", "hit", "gap", "status", "first"),
    [
        (1, 1, None, "succeeded", 1),
        (3599, 3599, None, "succeeded", 3599),
        (3599, None, None, "aborted", None),
        (3600, 3600, None, "succeeded", 3600),
        (3600, None, None, "failed", None),
        (3601, 3601, None, "failed", None),
        (3601, 3601, 3600, "unknown", None),
        (3601, None, 3601, "failed", None),
        (3601, 3600, 3599, "succeeded", None),
        (3601, 3599, 3600, "succeeded", 3599),
    ],
)
def test_interruption_at_deadline_and_gaps(end, hit, gap, status, first):
    clock = AttemptClock(1 / 60)
    for k in range(1, end + 1):
        clock.observe(k, None if k == gap else k == hit)
    result = clock.finish(end, interrupted=True)
    assert (result["attempt_status"], result["first_success_step"]) == (status, first)
    assert result["end_step"] == end
    assert bool(result["missing_reasons"]) == (gap is not None and first is None and gap <= 3600)


def test_duplicate_ticks_and_reuse_are_rejected():
    clock = AttemptClock(1 / 60)
    clock.observe(1, False)
    with pytest.raises(ValueError):
        clock.observe(1, True)
    with pytest.raises(ValueError):
        clock.finish(0)
    clock.finish(1)
    with pytest.raises(ValueError):
        clock.observe(2, False)
    with pytest.raises(ValueError):
        clock.finish(1)


@pytest.mark.parametrize("dt", [0, -1, None, True, float("nan"), float("inf")])
def test_invalid_period(dt):
    with pytest.raises(ValueError):
        AttemptClock(dt)
