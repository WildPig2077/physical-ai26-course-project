"""CPU tests of the 55 mm bridge intervention, without demonstrations or Isaac Sim."""

from copy import deepcopy

import numpy as np
import pytest

from scripts.diagnostics import house_visual_bridge as probe


def test_diagnostic_design():
    plan = probe.plan()
    assert not plan["rankable"] and not plan["training"] and plan["official_denominator"] == 0
    rows = plan["cases"]
    assert len(rows) == len({r["case_id"] for r in rows}) == 12
    assert [r["episode"] for r in rows] == list(range(12))
    assert plan["seed"] == 20261229
    for i, delta in enumerate([[0.055, 0.0], [-0.055, 0.0], [0.0, 0.055], [0.0, -0.055]]):
        original, moved, fixed = rows[3 * i : 3 * i + 3]
        assert [x["condition"] for x in (original, moved, fixed)] == ["original", "moved", "fixed_green"]
        assert original["source_case_id"] == f"dev_{list(probe.MOVES)[i]}_00"
        for key in ("source_case_id", "case_seed", "red_xy", "instruction", "lighting"):
            assert original[key] == moved[key] == fixed[key]
        assert moved["green_xy"] == fixed["green_xy"]
        np.testing.assert_allclose(np.subtract(moved["green_xy"], original["green_xy"]), delta, atol=1e-8)
        assert probe.project_mm(original["green_xy"], moved["green_xy"], delta) == pytest.approx(55)


def test_projection_is_signed():
    assert probe.project_mm([0.0, 0.0], [0.004, 0.050], [-0.055, 0.0]) == pytest.approx(-4)
    assert probe.project_mm([0.0, 0.0], None, [-0.055, 0.0]) is None


def test_physical_reset_must_be_paired():
    rows = probe.plan()["cases"][:3]
    for x in rows:
        reset = dict(
            joint_pos=[0] * 9,
            joint_vel=[0] * 9,
            object_quat_wxyz={},
            object_lin_vel={},
            object_ang_vel={},
            object_position={"green_block": [*x["green_xy"], 0.4], "red_block": [*x["red_xy"], 0.36]},
        )
        cam = dict(pos_m=[0.0] * 3, quat_wxyz=[1.0, 0.0, 0.0, 0.0], intrinsics=np.eye(3).tolist())
        x["start"] = dict(
            seed=x["case_seed"],
            robot_base={},
            warmup_action=[],
            instruction=x["instruction"],
            lighting=x["lighting"],
            light_color_rgb=[1.0] * 3,
            joint_pos=[0] * 9,
            reset=reset,
            cameras={k: cam for k in probe.ev.CAMERAS},
        )
    probe.check_reset(*rows)
    bad = deepcopy(rows)
    bad[2]["start"]["reset"]["joint_pos"][0] = 1.0
    with pytest.raises(ValueError, match="physical reset"):
        probe.check_reset(*bad)
    for x in rows[1:]:
        x["start"]["reset"]["object_position"]["red_block"][0] += 0.001
    with pytest.raises(ValueError, match="position"):
        probe.check_reset(*rows)


@pytest.fixture
def actor(tmp_path):
    rng = np.random.default_rng(525)
    uv = rng.uniform([-30.0, -10.0], [30.0, 10.0], size=(8, 2, 2)) + [[330.0, 300.0], [240.0, 315.0]]
    action = np.ones((8, 775, 8))
    action[:, :, :7] = [0.0, 0.2, 0.1, -2.25, 0.0, 2.4, 1.98]
    action[:, 215:640, 7] = -1.0
    for obj, rows in [(0, slice(380, None)), (1, slice(0, 380))]:
        xy = uv[:, obj] - uv[:, obj].mean(0)
        action[:, rows, 0] += xy[:, None, 0] * 0.003
        action[:, rows, 1] += xy[:, None, 1] * 0.004
    np.savez(tmp_path / "model.npz", **probe.student.fit(uv, action, version=2))
    return probe.load_v2(tmp_path)


def frame(green, red):
    im = np.full((480, 640, 3), [194, 168, 127], dtype=np.uint8)
    im[290:311, green - 14 : green + 15] = [10, 215, 12]
    im[305:326, red - 14 : red + 15] = [189, 40, 36]
    return im


def test_only_green_is_frozen_and_full_execution_is_checked(actor):
    q0 = np.array([0.0, -0.5934, 0.0, -2.356, 0.0, 1.57, 0.785, 0.04, 0.04])
    base = probe.FeatureIntervention(actor)
    base.predict(frame(321, 241), None, q0)
    green = base.raw[0].copy()
    image = frame(339, 244)
    policy = probe.FeatureIntervention(actor, green)
    planned = np.stack([policy.predict(image, None, q0) for _ in range(785)])
    assert policy.raw[1, 0] != base.raw[1, 0]
    assert policy.raw[0, 0] != green[0]
    np.testing.assert_array_equal(policy.uv[1], policy.raw[1])
    np.testing.assert_array_equal(policy.uv[0], green)
    np.testing.assert_array_equal(planned[-1], planned[774])
    row = dict(
        condition="fixed_green",
        fixed_green_uv=green,
        measured_uv=policy.raw.tolist(),
        used_uv=policy.uv.tolist(),
        detected_uv=policy.uv.tolist(),
        steps=len(planned),
    )
    d = dict(measured_uv=policy.raw, used_uv=policy.uv, planned_actions=actor.commands)
    trace = dict(joint_pos=q0[None], action=planned)
    probe.check_commands(actor, row, image, d, trace, green)
    with pytest.raises(ValueError, match="original green"):
        probe.check_commands(actor, row, image, d, trace, green + 1)
    bad = deepcopy(row)
    bad["used_uv"][1][0] += 1
    with pytest.raises(ValueError, match="red or green"):
        probe.check_commands(actor, bad, image, d, trace, green)
    planned[-1, 0] += 0.001
    with pytest.raises(ValueError, match="Executed actions"):
        probe.check_commands(actor, row, image, d, trace, green)


def test_bad_frozen_feature_is_rejected(actor):
    p = probe.FeatureIntervention(actor, [float("nan"), 305])
    with pytest.raises(ValueError, match="Invalid green"):
        p.predict(frame(332, 239), None, np.zeros(9))
