"""CPU-only placement and timing checks for the camera-free 2 x 2 comparison."""
import numpy as np
import pytest

from scripts.diagnostics import house_offcenter_audit as audit

drop = audit.drop


def test_factorial_and_reverse():
    settings = [drop.placement(k) for k in drop.ORDER]
    assert settings == [(0., 0., 0.), (0., 0., drop.OFFSET_DEG),
                        (*drop.OFFSET_XY, 0.), (*drop.OFFSET_XY, drop.OFFSET_DEG)]
    assert drop.ORDER[::-1] == ("both", "offset", "yaw", "aligned")
    with pytest.raises(ValueError):
        drop.placement("unknown")


def test_signed_half_turn_mean():
    assert audit.axial_mean(np.array([179., 1., 180.])) == pytest.approx(0., abs=1e-10)
    assert audit.axial_mean(np.array([-3., 175.])) == pytest.approx(-4.)
    with pytest.raises(ValueError):
        audit.axial_mean(np.array([0., 90.]))


@pytest.mark.parametrize("n", (30, 60))
def test_half_second_phase_and_strict_boundary(n):
    v = np.tile([.015, .006], n // 2)
    r = audit.alternation(v)
    assert r["threshold_changes"] == n-1
    assert r["odd_mean_mm_s"] == pytest.approx(15.)
    assert r["even_mean_mm_s"] == pytest.approx(6.)
    assert audit.alternation(np.tile([.012, .003], n // 2))["threshold_changes"] == 0


def test_geometric_centres_and_signed_angle_are_recovered():
    geom, cfg = audit.base.yaw.constants()
    gc = np.r_[drop.BRIDGE_XY, .364+.019277]
    for condition in drop.ORDER:
        dx, dy, angle = drop.placement(condition)
        rc = gc + [dx, dy, .019277+.017678+.003]
        trial = {}
        for name, centre, yaw, quat in (
                ("red", rc, drop.BRIDGE_DEG + angle, cfg.RED_FLAT_BASE_ROT_WXYZ),
                ("green", gc, drop.BRIDGE_DEG, cfg.GREEN_FLAT_TOP_ROT_WXYZ)):
            goal = drop.passive.command(centre, yaw, quat, *geom[name+"_block"])
            trial[name+"_position"] = goal[:3][None]
            trial[name+"_quat_wxyz"] = goal[3:][None]
        red, green, gy, delta = audit.relative(trial, geom)
        np.testing.assert_allclose(red[0], rc, rtol=0, atol=1e-10)
        np.testing.assert_allclose(green[0], gc, rtol=0, atol=1e-10)
        np.testing.assert_allclose(gy, drop.BRIDGE_DEG, rtol=0, atol=1e-9)
        np.testing.assert_allclose(delta, angle, rtol=0, atol=1e-9)
