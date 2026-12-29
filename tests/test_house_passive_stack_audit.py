"""CPU-only checks. No Isaac runtime, checkpoints or recorded data required."""
import numpy as np
import pytest

from scripts.diagnostics import house_passive_stack_audit as audit


def trace(hz):
    n = hz * 2
    t = {k: np.zeros(n) for k in audit.replay.MEASURES}
    home = np.deg2rad([0, -34, 0, -135, 0, 90, 45])
    t.update(step=np.arange(1, n + 1), q=np.tile(np.r_[home, .04, .04], (n, 1)),
             target=np.r_[home, 1.], contacts=np.tile([1., 2., 0., 0., 0., 0., 0.], (n, 1)))
    for name, z in (("green", 0.), ("red", .036955)):
        t[name] = np.zeros((n, 13))
        t[name][:, 3] = 1
        t[name + "_center_w"] = np.tile([0., 0., z], (n, 1))
    for name, value in (("measurement_valid", 1), ("up_offset_m", .036955),
                        ("finger_open_sum_m", .08), ("tcp_clearance_m", .1)):
        t[name].fill(value)
    return t


@pytest.mark.parametrize("hz", (60, 120))
def test_half_second_uses_preceding_position_and_strict_speed(hz):
    t = trace(hz)
    w = hz // 2
    t["red"][-w:, 0] = .001
    t["red"][-1, 7] = t["red_speed_m_s"][-1] = .015
    t["contacts"][-w-1, 0] = 0
    t["contacts"][-2, 3] = 1
    r = audit.passive_trace(t, hz)
    assert r["red_com_chord_peak_mm_s"] == hz
    assert r["red_com_net_max_mm"] == 1
    assert r["red_reported_peak_mm_s"] == 15
    assert r["supported_free_ticks"] == r["instant_ticks"] == w - 1
    assert r["red_speed_fail_ticks"] == 1


def test_six_vertices_can_return_to_the_same_position():
    xyz = np.zeros((31, 6, 3))
    xyz[1, 5, 1] = .002
    assert audit.motion(xyz, 60) == dict(chord_peak_mm_s=120., sampled_path_max_mm=4.,
                                         net_max_mm=0., span_max_mm=2.)


@pytest.mark.parametrize("field", ("step", "red", "q", "target", "planar_error_m", "green_speed_m_s"))
def test_reject_inconsistent_traces(field):
    t = trace(60)
    t[field].flat[-1] += 1
    if field == "red":
        t[field][0, 7] = .003
    with pytest.raises(ValueError):
        audit.passive_trace(t, 60)
