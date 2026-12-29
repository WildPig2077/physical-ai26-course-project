"""Small, deterministic CPU checks for the E diagnostic. No model, scene or simulator."""

import numpy as np
import pytest

from scripts.diagnostics.house_righting import controller, push, rollout, vision


HOME = np.r_[0., np.deg2rad(-34), 0., -.75*np.pi, 0., .5*np.pi, .25*np.pi, .04, .04].astype(np.float32)


def test_e_uses_the_two_rolls_without_the_reset_only_hold():
    args = rollout.build_parser().parse_args(
        ["--model-dir", "v4", "--out-dir", "trial", "--kind", "vision", "--raise-push"])
    assert args.indices == list(range(56, 80)) and args.raise_push
    specs = rollout.case_specs(args.indices)
    reference = list(rollout.reset.cases(9317, side_sweep=True))
    for i, (family, variant, red, green, roll) in specs.items():
        assert (family, "side_sweep", red, green, roll) == reference[i]
        assert variant == "E" and roll == (-90 if i % 2 == 0 else 90)
    with pytest.raises(ValueError):
        rollout.case_specs([56, 56])
    with pytest.raises(ValueError):
        rollout.case_specs([53])


def test_known_and_estimated_poses_share_the_same_path(monkeypatch):
    spec = rollout.case_specs([56])[56]
    pose, reference, info = rollout.prepare("known", HOME, None, None, spec)
    assert info["ok"]
    rgb = np.zeros((480, 640, 3), dtype=np.uint8)

    def detector(image, *, pos_m, quat_wxyz, intrinsics):
        assert image is rgb and (pos_m, quat_wxyz, intrinsics) == (1, 2, 3)
        return dict(pose, reason="side")

    monkeypatch.setattr(vision, "estimate", detector)
    # No case data are needed for a vision plan. Extra sensor fields stay outside the detector.
    cam = dict(pos_m=1, quat_wxyz=2, intrinsics=3, blocks="unused", frame=1)
    _, actual, meta = rollout.prepare("vision", HOME, rgb, cam, None)
    assert info == meta and set(reference) == set(actual)
    for key in reference:
        np.testing.assert_array_equal(actual[key], reference[key])
    _, stationary, plan = rollout.prepare("hold", HOME, None, None, None)
    assert not stationary and not plan["ok"] and plan["violations"] == ["stationary_control"]


def test_raise_preserves_gate_timing_and_changes_only_vertical_targets():
    spec = rollout.case_specs([56])[56]
    _, base, original = rollout.prepare("known", HOME, None, None, spec)
    _, lifted, meta = rollout.prepare("known", HOME, None, None, spec, raise_push=True)
    assert original["ok"] and meta["ok"] and meta["push_raise_mm"] == 2.
    assert [len(lifted[k]) for k in ("approach", "push", "exit", "cancel")] == [174, 72, 174, 174]
    for key in ("approach", "cancel"):
        np.testing.assert_array_equal(base[key], lifted[key])
    np.testing.assert_array_equal(base["exit"][30:], lifted["exit"][30:])
    q = np.tile(np.r_[base["approach"][-1], .04, .04], (4, 1))
    history = push.geometry(q, meta)
    assert push.gate(history) and not push.gate(history[:-1])
    history[-1, 0] += .26  # 0.26 mm in one 60 Hz tick exceeds 15 mm/s.
    assert not push.gate(history)
    p, rot = push.p.arm.forward(base["push"])
    z, orientation = push.p.arm.forward(lifted["push"])
    np.testing.assert_allclose(z[:, :2], p[:, :2], atol=1e-6, rtol=0)
    np.testing.assert_allclose(z[17:, 2] - p[17:, 2], .002, atol=1e-6, rtol=0)
    np.testing.assert_allclose(orientation, rot, atol=1e-5, rtol=0)
    ctrl = controller.Controller(HOME)
    first = ctrl.update(base["approach"][0], HOME, np.zeros(9))
    assert first.shape == (8,) and first.dtype == np.float32 and first[-1] == 1.


def test_rejected_geometry_stays_rejected_when_raised():
    spec = rollout.case_specs([58])[58]
    for raised in (False, True):
        _, _, meta = rollout.prepare("known", HOME, None, None, spec, raise_push=raised)
        assert not meta["ok"] and set(meta["violations"]) <= {"roof_bridge", "tool_bridge"}


def test_last_thirty_need_two_table_loads_and_no_lateral_touch():
    n = rollout.PREFIX + 1
    trace = {key: np.zeros(n) for key in ("red_tilt_deg", "green_tilt_deg", "red_speed_m_s",
                                         "green_speed_m_s", "roof_bridge_norm_N")}
    trace["contacts"] = np.zeros((n, 7))
    trace["contacts"][411:, 1:3] = .981
    assert rollout.righted(trace)["passed"]
    trace["roof_bridge_norm_N"][411] = .02
    trace["red_speed_m_s"][414] = .015
    trace["contacts"][440, 1] = 0.
    result = rollout.righted(trace)
    assert not result["passed"] and result["valid_steps"] == 27
    assert result["qualifying_steps"]["separate"] == 29


def test_raise_mm_is_local_and_old_flag_is_two_mm():
    args = ("known", HOME, None, None, rollout.case_specs([56])[56])
    _, baseline, _ = rollout.prepare(*args)
    _, alias, _ = rollout.prepare(*args, raise_push=True)
    for mm in (4, 0, 3, 2, 4):
        _, paths, meta = rollout.prepare(*args, raise_mm=mm)
        assert meta["ok"] and meta.get("push_raise_mm", 0) == mm
        np.testing.assert_array_equal(paths["approach"], baseline["approach"])
        np.testing.assert_array_equal(paths["exit"][30:], baseline["exit"][30:])
        if mm in (0, 2):
            for key in paths:
                np.testing.assert_array_equal(paths[key], (alias if mm else baseline)[key])
        xyz = push.p.arm.forward(paths["push"])[0]
        original = push.p.arm.forward(baseline["push"])[0]
        np.testing.assert_allclose(xyz[17:, 2] - original[17:, 2], mm/1000, rtol=0, atol=1e-6)
    for value in (True, 1, -1, 3., 5):
        with pytest.raises(ValueError):
            rollout.prepare(*args, raise_mm=value)
