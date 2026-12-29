"""CPU geometry tests. These do not establish physical support or grasp feasibility."""
import math

import numpy as np
import pytest

from scripts.diagnostics.house_xy_yaw_reset import apply, cases, errors, interior, pixel_evidence, target, unit


def test_geometry_pilot_and_control_order():
    tests = list(cases(9317))
    assert len(tests) == 56
    assert [v[1] for v in tests[:48]] == list("ABCD") * 12
    assert [v[2] for v in tests[48:54]] == [0, 45, 90, 135, 179, 180]
    assert [v[4] for v in tests[-2:]] == [-90, 90]
    assert all(v[0] == tests[48][0] for v in tests[48:])
    assert tests[48][0]["red_center_xy_m"] == tests[0][0]["red_center_xy_m"]


def test_end_poses_keep_the_same_d_centers_and_headings():
    full = list(cases(9317, side_sweep=True))
    assert len(full) == 80 and full[:56] == list(cases(9317))
    for d, left, right in zip(full[3:48:4], full[56::2], full[57::2], strict=True):
        assert d[0] == left[0] == right[0]
        assert d[2:4] == left[2:4] == right[2:4]
        assert left[1] == right[1] == "side_sweep"
        assert (left[4], right[4]) == (-90, 90)
        for spec in (left, right):
            q = unit(target((3.3, .90), spec[2], spec[4], .37, (1, 0, 0, 0),
                            (0, 0, 0), (1, 0, 0))["quat_wxyz"])
            assert apply(q, (0, 1, 0))[2] == pytest.approx(spec[4]/90)


@pytest.mark.parametrize("yaw", [0, 45, 90, 135, 179, 180])
@pytest.mark.parametrize("roll", [-90, 0, 90])
def test_pose_round_trip_respects_nominal_axis_and_roll(yaw, roll):
    center, axis = (.02, -.01, .003), (1, 0, 0)
    # An initial 90-degree asset rotation makes the nominal axis +Y.
    goal = target((3.25, .82), yaw, roll, .375, (1, 0, 0, 1), center, axis)
    x = np.radians(yaw)
    measured = unit(goal["quat_wxyz"])
    np.testing.assert_allclose(apply(measured, axis), [math.cos(x), math.sin(x), 0.], atol=1e-8)
    rotated_z = apply(measured, (0, 0, 1))
    assert rotated_z[2] == pytest.approx(1. if not roll else 0., abs=1e-8)
    test = errors(goal, goal["root_m"], -measured, center, axis)
    np.testing.assert_allclose(test["center_m"], [3.25, .82, .378], atol=1e-9)
    assert test["orientation_error_deg"] < 1e-6 and abs(test["directed_yaw_error_deg"]) < 1e-6
    flipped = target((3.25, .82), yaw + 180, roll, .375, (1, 0, 0, 1), center, axis)
    other = errors(goal, flipped["root_m"], flipped["quat_wxyz"], center, axis)
    assert other["orientation_error_deg"] == pytest.approx(180)
    assert other["xy_error_mm"] < 1e-6


def test_visibility_uses_visible_ids_and_exact_path_components():
    labels = {"0": "BACKGROUND", "1": "/red", "2": "/red/mesh", "3": "/redExtra"}
    image = np.array([[0, 1, 3], [2, 2, 0]])
    assert pixel_evidence(image, labels, "/red") == {"ids": [1, 2], "pixels": 3, "bbox_xyxy": [0, 0, 1, 1]}
    assert pixel_evidence(image, labels, "/green")["pixels"] == 0
    with pytest.raises(ValueError):
        unit([0., 0., 0., 0.])


def test_mask_boundaries_are_inclusive():
    assert interior({"bbox_xyxy": [1, 1, 638, 478]})
    for box in (None, [0, 1, 2, 3], [1, 0, 2, 3], [5, 8, 639, 20], [1, 2, 23, 479]):
        assert not interior({"bbox_xyxy": box})
