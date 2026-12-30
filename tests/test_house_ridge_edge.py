"""Step-236 partial inner-pad coverage. Synthetic contours, real FK/IK, no case IDs."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting import early_lift as lift, ridge_reseat as seat, ridge_track as track

HOME = np.r_[0., np.deg2rad(-34), 0., -3*np.pi/4, 0., np.pi/2, np.pi/4, .04, .04]


def scenario(monkeypatch, *, dx=7., roll=-90., gate=182, **changes):
    initial = dict(red_xy=[3.29, .845], red_yaw_deg=0., roll_deg=roll, green_xy=[3.45, .82], green_yaw_deg=0.)
    paths, plan = lift.side_plan.path(HOME, **initial)
    assert plan["ok"]
    n = lift.STEP-gate
    q = np.r_[paths["push"][n-1], .04, .04]
    slide = -lift.side_plan.geometry(q, plan)[0, 5] - 10.
    xy = 1000*np.asarray(initial["red_xy"]) - slide*np.asarray(plan["ridge_dir_xy"]) + [dx, 0.]
    obs = dict(observed=True, mean_edge_error_px=.2, low_deg=5., high_deg=10., turn_deg=8.,
               yaw_change_deg=0., xy_mm=xy.tolist())
    obs.update(changes)
    monkeypatch.setattr(lift.roof_observer, "estimate_turn", lambda *a, **k: obs)
    camera = dict(pos_m=None, quat_wxyz=None, intrinsics=None)
    return paths["push"], paths["exit"], n, q, plan, initial, None, camera


@pytest.mark.parametrize("dx", [-7., 7.])
@pytest.mark.parametrize("roll", [-90., 90.])
@pytest.mark.parametrize("gate", [174, 192])
def test_partial_coverage_reuses_seated_stroke_and_all_guards(monkeypatch, dx, roll, gate):
    args = scenario(monkeypatch, dx=dx, roll=roll, gate=gate)
    push, leave, offset = args[:3]
    a, b, event = track.choose(*args)
    assert event["applied"] and event["reason"] == "ridge_reseat"
    assert 0. < event["lower_edge_miss_mm"] < 2.
    assert event["tracking"]["reason"] == "covered" and not event["tracking"]["enabled"]
    assert event["stroke_mm"] == seat.STROKE_MM and event["slide_mm"] > lift.SLIDE_MM
    assert event["max_rate_ratio"] <= 1 and event["floor_mm"] >= 24.
    assert min(event[k] for k in ("tool_bridge_mm", "nominal_roof_gap_mm", "passive_nominal_mm")) >= 5.
    assert a.shape == push.shape and b.shape == leave.shape
    np.testing.assert_array_equal(a[:offset], push[:offset])
    assert not np.array_equal(a[offset:], push[offset:])
    np.testing.assert_allclose(b[-1], leave[-1], atol=2e-15, rtol=0.)


@pytest.mark.parametrize("changes,reason", [
    (dict(dx=0.), "already_turning"),
    (dict(low_deg=0.), "already_turning"),
    (dict(high_deg=20.), "normal"),
    (dict(mean_edge_error_px=1.6), "uncertain"),
    (dict(dx=10.), "distant"),
])
def test_unneeded_or_ambiguous_retries_preserve_both_arrays(monkeypatch, changes, reason):
    args = scenario(monkeypatch, **changes)
    a, b, event = track.choose(*args)
    assert not event["applied"] and event["reason"] == reason and "lower_edge_miss_mm" not in event
    assert a is args[0] and b is args[1]


def test_edge_retry_cannot_bypass_clearance(monkeypatch):
    args = scenario(monkeypatch)
    args[5].update(green_xy=[3.29, .6])
    a, b, event = track.choose(*args)
    assert not event["applied"] and event["reason"] == "reseat_rejected"
    assert event["lower_edge_miss_mm"] > 0. and "clearance" in event["error"]
    assert a is args[0] and b is args[1]
