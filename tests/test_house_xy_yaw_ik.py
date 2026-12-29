"""Synthetic checks. No recorded pose files, robot runtime or model weights needed."""
import numpy as np
import pytest

from scripts.diagnostics import house_xy_yaw_ik as ik
from scripts.diagnostics.house_xy_yaw_reset import target


def sample(red=103., green=2.):
    state = dict(warmup_steps=5, object_position={}, object_quat_wxyz={})
    row = dict(state=state, family="synthetic", variant="D", goals={}, measured={"step5": {}})
    upright = ([.270598, -.270598, .653281, .653281], [.697919, -.113615, .697919, -.113615])
    for i, (name, center, axis, _) in enumerate(ik.OBJECTS):
        yaw = (red, green)[i]
        xy = ([3.232, .783], [3.244, .907])[i]
        goal = target(xy, yaw, 0., (.36467, .39983)[i], upright[i], center, axis)
        row["goals"][name] = goal
        row["measured"]["step5"][name] = dict(center_m=goal["center_m"], directed_yaw_error_deg=0.)
        state["object_position"][name] = goal["root_m"]
        state["object_quat_wxyz"][name] = (-np.asarray(goal["quat_wxyz"])).tolist()
    return row


def test_frame_and_joint_sign():
    p, yaw = ik.targets([sample(35., 0.)])
    hand_z = .36467 + (.019756+.004291)/np.sqrt(2) + .1054 - .28
    np.testing.assert_allclose(p[0], [.433, .068, hand_z], atol=1e-7)
    q = ik.arm.decode(ik.SEEDS, p, ik.rotation(np.zeros(2)))
    q[:, 6] -= np.deg2rad(yaw)
    assert ik.check(q, p, yaw)[0].all()
    # Independent convention check. Apply the flange twist, then the robot base yaw.
    _, R = ik.arm.forward(q)
    hand_x = (R[:, :, 0]-R[:, :, 1]) / np.sqrt(2.)
    np.testing.assert_allclose(np.degrees(np.arctan2(hand_x[:, 0], -hand_x[:, 1])), yaw, atol=.001)
    q[:, 6] += 2*np.deg2rad(yaw)
    assert ik.check(q, p, yaw)[2][0] == pytest.approx(70., abs=.001)


def test_short_turn_and_joint_limit_are_distinct():
    s = ik.solve([sample()])["methods"]
    assert s["direct_minus"]["valid_pairs"] == 1
    assert s["shortest_fixed"]["valid_pairs"] == 0
    assert s["equivalent"]["valid_pairs"] == s["directed_seven"]["valid_pairs"] == 1
    assert s["equivalent"]["max_j7_difference_deg"] < 90


def test_boundary_and_half_turn():
    raw = np.array([179., 1., 0., -90.])
    q = np.tile(ik.SEEDS, (2, 1))
    alt = ik.equivalent(q, (raw+90) % 180 - 90)
    np.testing.assert_allclose((alt-raw+90) % 180, 90.)
    np.testing.assert_allclose(np.abs(np.diff(alt.reshape(-1, 2), axis=1)).ravel(), [2., 90.])
    assert np.all(np.abs(q[:, 6]-np.radians(alt)) <= ik.arm._HIGH[6])


@pytest.mark.parametrize("corrupt", ["warmup", "center", "rotation", "side"])
def test_refuse_invalid_or_side_pose(corrupt):
    row = sample()
    if corrupt == "warmup":
        row["state"]["warmup_steps"] = 4
    elif corrupt == "center":
        row["state"]["object_position"]["red_block"][0] += .01
    elif corrupt == "rotation":
        row["state"]["object_quat_wxyz"]["red_block"] = [0.]*4
    else:
        row["goals"]["red_block"]["roll_deg"] = 90
    with pytest.raises(ValueError):
        ik.targets([row])
