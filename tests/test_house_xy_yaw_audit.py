"""CPU-only guard tests for the yaw pilot. Run from the evaluated checkout."""
import numpy as np
import pytest

from scripts.diagnostics import house_xy_yaw_audit as audit


def test_run_lengths_ignore_step_zero_and_keep_interruptions():
    assert audit.longest(np.asarray([0, 1, 1, 0, 1, 1, 1], bool)) == 3
    assert audit.longest(np.zeros(5, bool)) == 0
    assert audit.longest(np.ones(30, bool)) == 30


def test_unpaired_cases_and_different_images_never_look_identical():
    a = ({"case_id": "X"}, (1, 2, "physics", "front", "wrist"))
    b = ({"case_id": "X"}, (1, 2, "physics", "new", "wrist"))
    rows = audit.merge({0: a, 1: a}, {0: b})
    assert [r["paired_design"] for r in rows] == [1, 1, 0]
    assert [r["identical_front"] for r in rows] == [0, 0, None]
    assert rows[0]["identical_physics"] == rows[0]["identical_wrist"] == 1
    with pytest.raises(ValueError, match="different reset"):
        audit.merge({0: a}, {0: (b[0], (9, *b[1][1:]))})


@pytest.mark.parametrize("step", [0, 774, 775, 1199])
def test_replan_rejects_changed_prefix_or_hold(monkeypatch, step):
    cmd = np.ones((775, 8), np.float32)
    cmd[:, 0] = np.linspace(0., .1, len(cmd))
    meta = {"ok": True, "violations": []}
    monkeypatch.setattr(audit.run, "make_plan", lambda *a: (cmd, meta))
    row = dict(start={"joint_pos": [0.]*9}, mode="gt", pose_input={}, plan=meta, steps=1200)
    trace = dict(commands=cmd.copy(), action=cmd[np.minimum(np.arange(1200), 774)])
    assert audit.replan(None, row, trace, {}) == (None, {}, 0.)
    trace["action"][step, 7] = -1.
    with pytest.raises(ValueError, match="action mismatch"):
        audit.replan(None, row, trace, {})


def test_rejected_plan_is_not_executed_or_counted_as_lost():
    pose = {"red": None, "green": None}
    row = dict(start={"joint_pos": [0.]*9}, mode="gt", pose_input=pose, plan={"reason": "missing_color"})
    empty = np.empty((0, 8), np.float32)
    assert audit.replan(None, row, dict(commands=empty, action=empty), pose)[0] == "missing_color"


def test_first_hold_is_after_command_one():
    # The discarded observation at index zero would otherwise create a false pass.
    t = {k: np.zeros(30) for k in audit.run.paired.SCALARS}
    t.update(step=np.arange(30), action=np.ones((29, 8)), contacts=np.zeros((30, 7)))
    t["up_offset_m"][:] = .037
    t["finger_open_sum_m"][:] = .08
    t["tcp_clearance_m"][:] = .05
    assert audit.run.replay.stacked(t).all()
    with pytest.raises(ValueError, match="First sustained"):
        audit.run.outcomes(t, None, None, True)


def test_source_and_nested_metric_mismatch():
    with pytest.raises(ValueError, match="manifest"):
        audit.sources({})
    with pytest.raises(ValueError, match="events.open"):
        audit.same({"open": None}, {"open": 730}, "events")
