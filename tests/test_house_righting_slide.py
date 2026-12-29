"""CPU tests use ideal motions to isolate the diagnostic definitions."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting import slide


def side():
    n = slide.audit.K+1
    contacts = np.zeros((n, 7))
    contacts[:, 2] = .981
    contacts[175:186, 3] = .5
    center = np.zeros((n, 3))
    center[:, 2] = (slide.TABLE + slide.W)/1000
    center[:, 1] = -np.clip(np.arange(n)-175, 0, 10)/1000
    quat = np.tile([0., -np.sin(np.pi/8), np.cos(np.pi/8), 0.], (n, 1))
    return contacts, center, quat


def measure(contacts, center, quat, finger="left"):
    return slide.motion(contacts, center, quat, 174, finger, [0., -1.])


def test_translation_is_detected_and_uses_intervals_not_frames():
    result = measure(*side())
    assert result["tip_steps"]==result["loaded_steps"]==11
    assert result["pre_balance_intervals"]==10
    assert result["advance_mm"]==pytest.approx(10.)
    assert result["advance_minus_010_mm"]==pytest.approx(9.)
    assert result["first10_mm"]==pytest.approx(10.)
    assert result["edge_peak_mm"]==pytest.approx(10.)
    assert result["peak_yaw_deg"]==pytest.approx(0.)


def test_rigid_rotation_around_stationary_edge_has_no_unavoidable_advance():
    contacts, center, quat = side()
    center[:, 1] = 0.
    vertices, _, _ = slide.prism(quat, center*1000)
    pivot = vertices[0, :4][vertices[0, :4, 2].argmin()]
    angle = np.deg2rad(np.clip(np.arange(len(center))-175, 0, 10)*5.)
    q = np.column_stack((np.cos(angle/2), np.sin(angle/2), np.zeros((len(angle), 2))))
    moved = slide.audit.rotate(q[:, None, :], vertices-pivot)+pivot
    # The center moves, but at least one material point can stay stationary.
    assert np.ptp(moved.mean(1)[:, 1])>1.
    assert np.max(slide.advance(moved, [0., -1.]))<1e-10


@pytest.mark.parametrize("channel", (2, 3))
def test_missing_endpoint_breaks_both_intervals_and_fixed_window(channel):
    contacts, center, quat = side()
    contacts[180, channel] = 0.
    result = measure(contacts, center, quat)
    assert result["loaded_steps"]==10 and result["pre_balance_intervals"]==8
    assert result["first10_mm"] is None and result["turn_at_10_deg"] is None
    assert result["advance_mm"]==pytest.approx(8.)


def test_no_active_finger_force_is_not_zero_slide():
    result = measure(*side(), finger="right")
    assert result["tip_steps"]==0
    assert result["advance_mm"] is None and result["first10_mm"] is None


def test_reverse_motion_does_not_reduce_positive_forward_travel():
    contacts, center, quat = side()
    center[180:, 1] += .002
    assert measure(contacts, center, quat)["advance_mm"]==pytest.approx(9.)


def test_nonfinite_truncated_or_misscaled_inputs_are_invalid():
    contacts, center, quat = side()
    with pytest.raises(ValueError):
        measure(contacts[:-1], center, quat)
    with pytest.raises(ValueError):
        slide.motion(contacts, center, quat, 174, "left", [0., -2.])
    quat[175, 2] = np.nan
    with pytest.raises(ValueError):
        measure(contacts, center, quat)


def test_denominator_keeps_refusals_but_rejects_incomplete_or_repeated_cases(monkeypatch):
    def check(root, kind, weight, legacy, raise_mm):
        assert kind=="known" and raise_mm==2
        return [dict(index=i, righted_at_440=0, stacked=0, pushed=0, plan_ok=0) for i in root]

    monkeypatch.setattr(slide.audit, "batch", check)
    left, right = range(56, 68), range(68, 80)
    result = slide.group("c-known-2", [left, right], None, False)
    assert len(result)==24 and all(r["action"]=="rejected" for r in result)
    for invalid in ([left], [left, left], [left, range(68, 81)]):
        with pytest.raises(ValueError):
            slide.group("c-known-2", invalid, None, False)
