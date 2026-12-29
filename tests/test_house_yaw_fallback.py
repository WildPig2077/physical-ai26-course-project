"""Use the existing synthetic v4 fixture, without cameras, weights or Isaac."""
import inspect

import numpy as np
import pytest

from scripts.diagnostics import house_yaw_fallback as retry
import test_house_yaw_commands as baseline
from test_house_yaw_commands import GREEN, Q0, RED

synthetic_v4 = baseline.synthetic_v4


def test_checks_track_the_frozen_planner():
    marker = "    cmd = np.column_stack"
    original = inspect.getsource(retry.original.plan)
    checked = inspect.getsource(retry._validate)
    assert original[original.index(marker):] == checked[checked.index(marker):]


def test_already_valid_plan_is_unchanged(synthetic_v4):
    args = (synthetic_v4, Q0, RED, GREEN, 62.5, 98.9)
    old, before = retry.original.plan(*args)
    new, after = retry.plan(*args)
    assert before["ok"] and before == after
    np.testing.assert_array_equal(new, old)


def test_other_direction_passes_all_original_checks(synthetic_v4):
    args = (synthetic_v4, Q0, RED, GREEN, 45., 135.5)
    old, before = retry.original.plan(*args)
    new, after = retry.plan(*args)
    assert before["violations"] == ["joint_limit_or_saturation"]
    assert after["ok"] and not after["violations"]
    assert after["fallback"] == dict(original=before, tested=24, feasible=1)
    assert after["turn_deg"] == pytest.approx(before["turn_deg"] + 180.)
    assert after["min_margin_deg"] > 0.
    np.testing.assert_array_equal(new[:316], old[:316])
    np.testing.assert_array_equal(new[:, [0, 1, 2, 3, 4, 5, 7]], old[:, [0, 1, 2, 3, 4, 5, 7]])
    q = np.vstack([Q0[:7], new[:, :7]])
    assert (np.abs(np.diff(q, axis=0)) / retry.DT <= retry.RATES).all()


def test_unfixable_joint_rate_remains_rejected(synthetic_v4):
    q0 = Q0.copy()
    q0[0] = 2.8
    args = (synthetic_v4, q0, RED, GREEN, 45., 135.5)
    old, before = retry.original.plan(*args)
    new, after = retry.plan(*args)
    assert not before["ok"] and not after["ok"]
    assert "joint_target_rate" in after["violations"]
    assert after["fallback"]["feasible"] == 0
    np.testing.assert_array_equal(new, old)
