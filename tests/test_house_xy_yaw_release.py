"""Synthetic checks. No GPU, private model, recordings or network."""
import numpy as np
import pytest

from scripts.diagnostics import house_xy_yaw_release as rel


def synthetic(cap=2, shift=.2):
    home = np.array([0., np.deg2rad(-34), 0., -.75*np.pi, 0., .5*np.pi, .25*np.pi])
    base = np.tile(np.r_[home, 1.], (775, 1)).astype(np.float32)
    base[215:640, 7] = -1.
    q = np.tile(home, (740, 1))
    q[222, 1] += shift
    commands, dz, info = rel.adjust(base, q[222], cap)
    trace = dict(base_commands=base, joint_pos=q, release_q222_rad=q[222].copy(),
                 commands=commands, release_down_mm=dz)
    return trace, dict(release=dict(info, observed_step=222, command_rows=[495, 615, 655, 715]))


@pytest.mark.parametrize("cap", [2, 5])
def test_observed_step_and_cap(cap):
    t, row = synthetic(cap)
    before = t["base_commands"]
    assert rel.verify_change(t, row, cap) == cap
    assert t["release_down_mm"][496] > 0
    assert np.all(t["release_down_mm"][615:656] == cap)
    np.testing.assert_array_equal(t["commands"][:496], before[:496])
    np.testing.assert_array_equal(t["commands"][715:], before[715:])
    np.testing.assert_array_equal(t["commands"][:, 7], before[:, 7])
    with pytest.raises(ValueError, match="adjustment"):
        rel.verify_change(t, row, 7-cap)
    t["release_q222_rad"] = t["joint_pos"][221]
    with pytest.raises(ValueError, match="q222"):
        rel.verify_change(t, row, cap)


def test_no_shift_and_changed_opening():
    t, row = synthetic(shift=0)
    assert rel.verify_change(t, row, 2) == 0
    np.testing.assert_array_equal(t["commands"], t["base_commands"])
    t["commands"][640, 7] = -1.
    with pytest.raises(ValueError, match="adjustment"):
        rel.verify_change(t, row, 2)


@pytest.mark.parametrize("step", [495, 639, 715])
def test_changed_prefix_hold_or_exit(step):
    t, row = synthetic()
    t["commands"][step, 0] += .001
    with pytest.raises(ValueError, match="adjustment"):
        rel.verify_change(t, row, 2)


def test_jerk_measures_seven_angles_and_includes_final_sample():
    t = np.arange(11)/60
    q = np.tile((t**3)[:, None], (1, 9))
    q[:, 7:] *= 1e6
    assert rel.jerk(q) == pytest.approx(6*8/60)
    q[-1, 0] += 1
    assert rel.jerk(q) > 1000


def test_changed_summary_fails_before_trace_read(tmp_path):
    (tmp_path/"bedge").mkdir()
    (tmp_path/"bedge"/"summary.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="changed summary"):
        rel.manifest(tmp_path, {"bedge": range(40, 48)}, 0)


def test_frozen_and_live_rgb_cannot_be_swapped():
    old = dict(start_front_rgb=np.zeros((2, 3, 3), np.uint8))
    live = dict(start_front_rgb=np.ones((2, 3, 3), np.uint8))
    assert rel.plan_source("archive", old, "now", live, 5)[0] == "now"
    live["frozen_front_rgb"] = old["start_front_rgb"].copy()
    assert rel.plan_source("archive", old, "now", live, 2)[0] == "archive"
    with pytest.raises(ValueError, match="live RGB"):
        rel.plan_source("archive", old, "now", live, 5)
    live["frozen_front_rgb"][0, 0, 0] = 1
    with pytest.raises(ValueError, match="substituted"):
        rel.plan_source("archive", old, "now", live, 2)


def test_shards_cover_same_indices_without_relying_on_order():
    for shards in (rel.BASE, rel.FIX):
        assert sorted(i for ids in shards.values() for i in ids) == list(range(48))
    assert list(rel.BASE["bbase"])[-4:] == list(rel.FIX["bfix2"])[:4]
    assert rel.FROZEN_IDS == [0, 1, 2, 3, 28, 29, 30, 31, 36, 37, 38, 39]
