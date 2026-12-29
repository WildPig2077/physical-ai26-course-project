"""Development gripper timing, swept clearance and bounded offsets."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting import grasp_dwell as guarded


def commands():
    x = np.ones((775, 8), np.float32)
    x[215:640, 7] = -1.
    return x


def sample():
    return dict(red=dict(xy_m=[0., 0.], yaw_deg=0.), green=dict(xy_m=[.08, .05], yaw_deg=90.))


@pytest.mark.parametrize("begin,dwell,toggles", [(215, 0, 2), (205, 3, 4), (199, 3, 6),
                                                 (193, 3, 8), (191, 2, 12)])
def test_binary_timing(begin, dwell, toggles):
    a = commands()
    trial = guarded._wave(a, begin, dwell)
    np.testing.assert_array_equal(trial[:begin], a[:begin])
    np.testing.assert_array_equal(trial[215:], a[215:])
    np.testing.assert_array_equal(trial[:, :7], a[:, :7])
    assert np.isin(trial[:, 7], [-1., 1.]).all()
    assert np.count_nonzero(np.diff(trial[:, 7])) == toggles
    total = trial[:215, 7].cumsum()
    depth = np.maximum.accumulate(total)-total
    assert depth.max() == depth[-1] == (4 if dwell else 0)


def test_swept_edge_also_checked_below_inflated_top():
    top = .038554 + .005
    center = [0., 0., .019277]
    axes = np.eye(3)[:2]
    half = [.032129, .019278]
    part = np.array([[[.05, 0., top-.001], [0., 0., top+.009]]])
    assert guarded._below(part, center, axes, half) == pytest.approx(.045-.032129)


@pytest.mark.parametrize("hazard", ["bridge", "roof", "table", "branch"])
def test_short_keeps_baseline_when_alternates_fail(monkeypatch, hazard):
    base = (sample(), commands(), dict(ok=True, selected_yaw_deg=[0., 90.]), dict(narrow=True))
    monkeypatch.setattr(guarded, "_original", lambda *args: base)
    monkeypatch.setattr(guarded.base.planner, "plan", lambda *args: (
        commands(), dict(ok=True, selected_yaw_deg=[180., 270.] if hazard == "branch" else [0., 90.])))
    gaps = [4.99 if hazard == name else 8. for name in ("bridge", "roof", "table")]
    monkeypatch.setattr(guarded, "sweep", lambda *args: gaps)
    assert guarded.plan(None, None, None, None, 0., refine=True) is base


@pytest.mark.parametrize("safe_at, expected_mm, narrow", [(12, 12, False), (16, 16, False), (18, 18, True)])
def test_centre_half_and_first_safe_shift(monkeypatch, safe_at, expected_mm, narrow):
    old = (sample(), commands(), dict(ok=True, selected_yaw_deg=[0.,90.]), dict(narrow=True))
    monkeypatch.setattr(guarded, "_original", lambda *args:old)

    def candidate(model, q, red, green, *angles):
        a = commands()
        a[0,0] = abs(float(red[0])*1000)
        return a, old[2]

    def sweep(q, cmd, pose, heading):
        mm = cmd[0,0]
        return (5.5 if mm >= safe_at else 5.49, 5., 5.)

    monkeypatch.setattr(guarded.base.planner, "plan", candidate)
    monkeypatch.setattr(guarded, "sweep", sweep)
    assert guarded.plan(None, None, None, None, 0.) is old
    _, cmd, _, info = guarded.plan(None, None, None, None, 0., refine=True)
    assert abs(info["ridge_shift_mm"]) == expected_mm
    assert info["narrow"] is narrow
    assert info["switches"] == (4 if narrow else 2)
    np.testing.assert_array_equal(cmd[215:,7], commands()[215:,7])


def test_bad_cycle_length_is_not_truncated():
    with pytest.raises(ValueError, match="cycle"):
        guarded._wave(commands(), 202, 2)
