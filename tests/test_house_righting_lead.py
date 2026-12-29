"""CPU-only synthetic tests. The runner still enforces measured gate and collisions."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting import gate_lead as lead


def setup(velocity=-.06, error=.003, bridge_y=.85):
    ref = np.array([0., .45, 0., -2., 0., 2.45, .78])
    q = np.r_[ref, .04, .04]
    q[lead.J] -= error
    qd = np.zeros(9)
    qd[lead.J] = velocity
    pose = dict(red_xy=[3.42, .81], red_yaw_deg=0., green_xy=[3.25, bridge_y], green_yaw_deg=0.)
    return q, ref, pose, qd


@pytest.mark.parametrize("velocity,error", [(-.005, .003), (.05, .003), (-.05, .001), ([-.06, .001], .003)])
def test_inactive_is_original_for_all_eighteen_commands(velocity, error):
    q, ref, pose, qd = setup(velocity, error)
    old = lead.base.pulse(q, ref, pose)
    now = lead.pulse(q, ref, pose, qd)
    assert now["lead_rad"] == 0
    cmd = np.r_[ref, 1.].astype(np.float32)
    for k in range(174, 192):
        assert np.array_equal(lead.adjust(cmd, now, k), lead.base.adjust(cmd, old, k))


@pytest.mark.parametrize("sign", [1, -1])
def test_both_signs_respect_pulse_duration_total_and_command_rate(sign):
    q, ref, pose, qd = setup(-.06 * sign, .003 * sign)
    data = lead.pulse(q, ref, pose, qd)
    cmd = np.r_[ref, 1.].astype(np.float32)
    assert data["outward_mm"] > 2 and data["lead_rad"] == sign*.0036
    u = np.array([lead.adjust(cmd, data, k) for k in range(174, 192)])
    expect = sign*np.repeat([.0072, .0036, -.0027], [8, 5, 5])
    np.testing.assert_allclose(u[:,lead.J], np.column_stack((expect, expect)), atol=2e-9)
    assert (u[:,[1,3,4,5,6,7]] == cmd[[1,3,4,5,6,7]]).all()
    assert (np.abs(np.diff(np.vstack([cmd,u,cmd]), axis=0)[:,:7])*60 <= lead.up.p.LIMIT).all()
    with pytest.raises(ValueError):
        lead.adjust(cmd, data, 192)


def test_original_safe_extra_clearance_not_safe():
    data = lead.pulse(*setup(bridge_y=.9224))
    assert data["safe"] and data["clearance_mm"][2] >= 5
    assert data["lead_clearance_mm"][2] < 5 and data["lead_rad"] == 0


def test_bad_measured_rates_and_outsize_lead_fail_closed():
    q, ref, pose, qd = setup()
    data = lead.pulse(q, ref, pose, qd)
    qd[0] = np.nan
    with pytest.raises(ValueError):
        lead.pulse(q, ref, pose, qd)
    with pytest.raises(ValueError):
        lead.adjust(np.r_[ref,1.], dict(data,lead_rad=.003601), 174)
