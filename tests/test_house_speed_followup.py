"""Small synthetic checks without simulator assets or downloaded traces."""
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.diagnostics import house_speed_followup as audit


def test_values_must_be_strictly_separated_without_a_correlation_threshold():
    speed = np.tile([2., 4.], 15)
    for s in (speed, speed[::-1]):
        row = audit.alternation(s)
        assert row["parity_separated"] == row["parity_variance_share"] == 1
        assert row["speed_corr_lag1"] == pytest.approx(-1)
        assert row["speed_corr_lag2"] == pytest.approx(1)
        assert row["speed_diff1_rms_mm_s"] == 2 and row["speed_diff2_rms_mm_s"] == 0
    speed[0] = 4
    assert not audit.alternation(speed)["parity_separated"]
    flat = audit.alternation(np.zeros(30))
    assert flat["parity_variance_share"] is None and flat["speed_corr_lag1"] is None


@pytest.mark.parametrize("high,passed", [(.015, 15), (.014, 30)])
def test_motion_needs_one_preceding_pose_but_speed_is_post_step_only(high, passed):
    t = {k: np.zeros(31) for k in audit.replay.MEASURES}
    t.update(step=np.arange(31), step_dt_s=1/60,
             contacts=np.tile([1., 2., 0., 0., 0., 0., 0.], (31, 1)))
    for key, value in (("measurement_valid", 1), ("up_offset_m", .036955),
                       ("finger_open_sum_m", .08), ("tcp_clearance_m", .1)):
        t[key].fill(value)
    for name in ("red", "green"):
        t[name + "_position"] = np.zeros((31, 3))
        t[name + "_quat_wxyz"] = np.tile([1., 0., 0., 0.], (31, 1))
    t["red_position"][1, 0] = .002
    t["red_speed_m_s"] = np.r_[1., np.tile([high, .005], 15)]
    row = audit.diagnose(t)
    assert row["instant_ticks"] == passed and row["success"] == (passed == 30)
    assert row["parity_separated"] and row["red_vertex_net_max_mm"] == 0
    assert row["red_vertex_span_max_mm"] == pytest.approx(2)
    assert row["red_vertex_sampled_path_max_mm"] == pytest.approx(4)
    t["contacts"][1, 0] = 0
    with pytest.raises(ValueError, match="supported"):
        audit.diagnose(t)


def test_hash_mismatch_rejected_before_loading_trace():
    path = SimpleNamespace(name="ep000.npz", read_bytes=lambda: b"changed")
    with pytest.raises(ValueError, match="SHA mismatch"):
        audit.checked_trace(path, "0" * 64)
