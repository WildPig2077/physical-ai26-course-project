"""Small synthetic check of the analytic yaw adapter. No private inputs or Isaac Lab."""
import numpy as np
import pytest

from scripts.diagnostics import house_yaw_commands as cmd
from scripts.advanced import house_visual_il as arm
from scripts.diagnostics import house_xy_yaw_rollout as rollout
from scripts.diagnostics.house_xy_yaw_ik import SEEDS

Q0 = np.array([0., np.deg2rad(-34.), 0., -.75*np.pi, 0., .5*np.pi, .25*np.pi, .04, .04])
RED = np.array([3.44, .85])
GREEN = np.array([3.31, .84])


@pytest.fixture(scope="module")
def synthetic_v4():
    """A procedural test fixture with a vertical approach, lift and release."""
    x = np.arange(775)
    events = np.array([215, 640])
    def ease(start, end):
        t = np.clip((x-start)/(end-start), 0., 1.)
        return t**3*(10-15*t+6*t*t)
    c = ease(315, 495)
    anchors = np.array([[GREEN[1]-.35, 3.30-GREEN[0]], [RED[1]-.35, 3.30-RED[0]]])
    gains = np.column_stack([c, 1.-c])
    h = (.214 + .075*(1.-ease(107, 215)) + .095*ease(265, 360)
         - .057*ease(490, 600) + .08*ease(675, 774))
    p = np.column_stack([gains @ anchors, h])
    k = np.sqrt(.5)
    rot = np.tile([[-k, -k, 0.], [-k, k, 0.], [0., 0., -1.]], (len(x), 1, 1))
    reference = arm.decode(gains @ SEEDS[::-1], p, rot)
    return dict(version=np.array(4), sigma=np.array(4), grasp_raise_m=np.array(.005),
                startup_end=np.array(107), events=events, mean_p=p, mean_R=rot, gains=gains,
                beta=np.zeros((2,5)), xy0=anchors, reference=reference,
                grip=np.where((x>=215) & (x<640), -1., 1.))


@pytest.mark.parametrize("a,b", [(0., 0.), (62.5, 98.9), (179., 1.), (1., 179.), (104., 2.), (90., 0.)])
def test_endpoint_geometry_and_continuity(synthetic_v4, a, b):
    actions, meta = cmd.plan(synthetic_v4, Q0, RED, GREEN, a, b)
    assert actions.shape == (775, 8) and actions.dtype == np.float32
    assert meta["ok"] and not meta["violations"]
    assert abs(meta["turn_deg"]) == pytest.approx(abs((b-a+90) % 180-90))
    assert meta["min_margin_deg"] > 0
    np.testing.assert_array_equal(actions[:, 7], synthetic_v4["grip"])
    q = actions[:, :7].astype(float)
    assert (np.abs(np.diff(np.vstack([Q0[:7], q]), axis=0)) * 60 <= cmd.RATES).all()
    hand, rot = arm.forward(q)
    tcp = hand + .1034 * rot[:, :, 2]
    xy = np.column_stack([3.30-tcp[:, 1], .35+tcp[:, 0]])
    np.testing.assert_allclose(xy[[215, 640]], [RED, GREEN], atol=1e-5, rtol=0)
    axis = rot[:, :, 0] - rot[:, :, 1]
    heading = np.degrees(np.arctan2(axis[:, 0], -axis[:, 1]))
    assert np.max(abs((heading[107:316]-a+90) % 180-90)) < .1
    assert np.max(abs((heading[495:]-b+90) % 180-90)) < .1


def test_no_yaw_is_equivalent_to_v4(synthetic_v4):
    # Use synthetic calibration returning unchanged anchors for any first image.
    weights = synthetic_v4.copy()
    weights["beta"] = np.zeros((2, 5))
    weights["beta"][:, [0, 2]] = weights["xy0"]
    xy = arm.map_pixels(np.zeros((2, 2)), weights["beta"])
    world = np.column_stack([3.30-xy[:, 1], .35+xy[:, 0]])
    assert np.allclose(world, [GREEN, RED])
    baseline = arm.trajectory(np.zeros((2, 2)), Q0, weights)
    candidate, _ = cmd.plan(weights, Q0, world[1], world[0], 0., 0.)
    np.testing.assert_allclose(candidate, baseline, atol=1e-6, rtol=0)


@pytest.mark.parametrize("q,angle", [(Q0[:7], 4.), (Q0, np.nan), (Q0, np.inf)])
def test_bad_measurements_are_rejected(synthetic_v4, q, angle):
    with pytest.raises(ValueError, match="Expected finite"):
        cmd.plan(synthetic_v4, q, RED, GREEN, angle, 0.)


def test_impossible_anchor_not_executable(synthetic_v4):
    _, meta = cmd.plan(synthetic_v4, Q0, [12., 12.], GREEN, 10., 30.)
    assert not meta["ok"] and "endpoint_xy" in meta["violations"]


def test_command_shape_and_missing_detection():
    pose = dict(red=dict(xy_m=RED, yaw_deg=20.), green=dict(xy_m=GREEN, yaw_deg=0.))
    with pytest.raises(ValueError, match="Invalid 775"):
        rollout.make_plan(lambda *args: (np.ones((10, 8), np.float32), {}), None, Q0, pose)
    pose["red"] = None
    assert rollout.make_plan(None, None, Q0, pose) == (None, {"reason": "missing_color"})
