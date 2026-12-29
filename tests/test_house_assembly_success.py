"""Offline unit tests for Advanced Level House Assembly success criteria and state machine."""

from __future__ import annotations

import math
import os
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")
ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "packages/simulator/src/simulator"
TASK = SIM / "tasks/house_assembly"


@pytest.fixture
def house_modules(monkeypatch):
    lab = Path(os.getenv("ISAACLAB_ROOT", ROOT / "dependencies/IsaacLab"))
    math_file = lab / "source/isaaclab/isaaclab/utils/math.py"
    if not math_file.exists():
        pytest.skip("Initialize dependencies/IsaacLab or set ISAACLAB_ROOT")
    math_mod = SimpleNamespace(**runpy.run_path(str(math_file)))
    monkeypatch.setitem(sys.modules, "isaaclab.utils.math", math_mod)
    success_dict = runpy.run_path(str(TASK / "success.py"))
    success_mod = SimpleNamespace(**success_dict)
    monkeypatch.setitem(sys.modules, "simulator.tasks.house_assembly.success", success_mod)
    startup_mod = SimpleNamespace(**runpy.run_path(str(TASK / "startup.py")))
    monkeypatch.setitem(sys.modules, "simulator.tasks.house_assembly.startup", startup_mod)
    monkeypatch.setitem(sys.modules, "leisaac.datagen.state_machine.base", SimpleNamespace(StateMachineBase=object))
    sm_dict = runpy.run_path(str(SIM / "datagen/state_machine/house_assembly.py"))
    sm_mod = SimpleNamespace(**sm_dict)
    return success_mod, sm_mod, math_mod


class Scene(dict):
    pass


def _quat_z(angle_rad: float) -> torch.Tensor:
    return torch.tensor([math.cos(angle_rad / 2.0), 0.0, 0.0, math.sin(angle_rad / 2.0)], dtype=torch.float32)


def _quat_x(angle_rad: float) -> torch.Tensor:
    return torch.tensor([math.cos(angle_rad / 2.0), math.sin(angle_rad / 2.0), 0.0, 0.0], dtype=torch.float32)


def _make_stacked_env(success_mod, math_mod, n: int = 1, yaw_rad: float = 0.0):
    """Build a mock multi-env scene with red_block perfectly centered on flat-top green_block."""
    scene = Scene()
    scene.env_origins = torch.zeros(n, 3, dtype=torch.float32)

    q_yaw = _quat_z(yaw_rad).unsqueeze(0).expand(n, 4)
    q_grn = math_mod.quat_mul(
        q_yaw,
        torch.tensor(success_mod.GREEN_FLAT_TOP_ROT_WXYZ, dtype=torch.float32).unsqueeze(0).expand(n, 4),
    )
    q_red = math_mod.quat_mul(
        q_yaw,
        torch.tensor(success_mod.RED_FLAT_BASE_ROT_WXYZ, dtype=torch.float32).unsqueeze(0).expand(n, 4),
    )

    green_center = torch.tensor([3.28, 0.86, 0.383275], dtype=torch.float32).unsqueeze(0).expand(n, 3).clone()
    red_center = green_center.clone()
    red_center[:, 2] += success_mod.NOMINAL_STACK_DZ_M

    # Recover exact root positions so object_center_w(...) equals the desired geometric centers.
    g_off = math_mod.quat_apply(
        q_grn,
        torch.tensor(success_mod.GREEN_CENTER_IN_ROOT, dtype=torch.float32).unsqueeze(0).expand(n, 3),
    )
    r_off = math_mod.quat_apply(
        q_red,
        torch.tensor(success_mod.RED_CENTER_IN_ROOT, dtype=torch.float32).unsqueeze(0).expand(n, 3),
    )
    green_pos = green_center - g_off
    red_pos = red_center - r_off

    scene["green_block"] = SimpleNamespace(
        data=SimpleNamespace(
            root_pos_w=green_pos,
            root_quat_w=q_grn.clone(),
            root_lin_vel_w=torch.zeros(n, 3, dtype=torch.float32),
        )
    )
    scene["red_block"] = SimpleNamespace(
        data=SimpleNamespace(
            root_pos_w=red_pos,
            root_quat_w=q_red.clone(),
            root_lin_vel_w=torch.zeros(n, 3, dtype=torch.float32),
        )
    )

    joint_names = [
        "panda_joint1",
        "panda_joint2",
        "panda_joint3",
        "panda_joint4",
        "panda_joint5",
        "panda_joint6",
        "panda_joint7",
        "panda_finger_joint1",
        "panda_finger_joint2",
    ]
    joint_pos = torch.zeros(n, 9, dtype=torch.float32)
    joint_pos[:, 7:9] = 0.04  # open gripper (sum = 0.08 m)
    hand_pos = red_center.clone()
    hand_pos[:, 2] += 0.20  # safely retreated
    scene["robot"] = SimpleNamespace(
        data=SimpleNamespace(
            joint_names=joint_names,
            joint_pos=joint_pos,
            default_joint_pos=joint_pos.clone(),
            body_names=["panda_link0", "panda_hand"],
            body_pos_w=torch.stack([torch.zeros(n, 3), hand_pos], dim=1),
            body_quat_w=torch.tensor([1.0, 0.0, 0.0, 0.0]).view(1, 1, 4).expand(n, 2, 4).clone(),
            root_pos_w=torch.tensor([3.3, 0.35, 0.28]).unsqueeze(0).expand(n, 3).clone(),
            root_quat_w=torch.tensor([1.0, 0.0, 0.0, 0.0]).unsqueeze(0).expand(n, 4).clone(),
        )
    )
    ee_target = red_center.clone()
    ee_target[:, 2] += 0.12  # TCP well above roof apex
    scene["ee_frame"] = SimpleNamespace(
        data=SimpleNamespace(target_pos_w=ee_target.unsqueeze(1), target_frame_names=["end_effector"])
    )

    return SimpleNamespace(
        scene=scene,
        num_envs=n,
        device="cpu",
        episode_length_buf=torch.full((n,), 100, dtype=torch.int64),
    )


def test_perfect_stack_and_yaw_invariance(house_modules):
    success_mod, _, math_mod = house_modules
    for yaw_deg in (0.0, 25.0, -40.0, 90.0):
        env = _make_stacked_env(success_mod, math_mod, n=2, yaw_rad=math.radians(yaw_deg))
        m = success_mod.house_stack_metrics(env)
        assert torch.allclose(m["span_offset_m"], torch.zeros(2), atol=1e-5)
        assert torch.allclose(m["thick_offset_m"], torch.zeros(2), atol=1e-5)
        assert torch.allclose(m["up_offset_m"], torch.full((2,), success_mod.NOMINAL_STACK_DZ_M), atol=1e-5)
        assert (m["green_tilt_deg"] < 0.1).all()
        assert (m["red_tilt_deg"] < 0.1).all()
        assert (m["yaw_align_deg"] < 0.1).all()
        assert success_mod.house_stacked_instant(env).tolist() == [True, True]


def test_180_degree_roof_symmetry_passes_and_30_degree_fails(house_modules):
    success_mod, _, math_mod = house_modules
    env = _make_stacked_env(success_mod, math_mod, n=2)
    # Env 0: flip roof 180 deg around Z (symmetric roof -> valid)
    # Env 1: rotate roof 30 deg around Z (misaligned -> invalid)
    q180 = _quat_z(math.pi).unsqueeze(0)
    q30 = _quat_z(math.radians(30.0)).unsqueeze(0)
    env.scene["red_block"].data.root_quat_w[0:1] = math_mod.quat_mul(
        q180, env.scene["red_block"].data.root_quat_w[0:1]
    )
    env.scene["red_block"].data.root_quat_w[1:2] = math_mod.quat_mul(
        q30, env.scene["red_block"].data.root_quat_w[1:2]
    )
    # Re-center roots after rotation around center
    for i in range(2):
        g_c = success_mod.object_center_w(
            env.scene["green_block"].data.root_pos_w[i : i + 1],
            env.scene["green_block"].data.root_quat_w[i : i + 1],
            success_mod.GREEN_CENTER_IN_ROOT,
        )
        r_off = math_mod.quat_apply(
            env.scene["red_block"].data.root_quat_w[i : i + 1],
            torch.tensor([success_mod.RED_CENTER_IN_ROOT], dtype=torch.float32),
        )
        target_c = g_c.clone()
        target_c[:, 2] += success_mod.NOMINAL_STACK_DZ_M
        env.scene["red_block"].data.root_pos_w[i : i + 1] = target_c - r_off

    assert success_mod.house_stacked_instant(env).tolist() == [True, False]


def test_each_failure_mode_rejected(house_modules):
    success_mod, _, math_mod = house_modules
    # 7 negative cases: span offset, thick offset, hovering too high, tipped roof,
    # closed gripper, low TCP clearance, block moving too fast.
    env = _make_stacked_env(success_mod, math_mod, n=8)
    # Env 0: control positive
    # Env 1: span offset +20 mm (> 15 mm)
    env.scene["red_block"].data.root_pos_w[1, 0] += 0.020
    # Env 2: thick offset +15 mm (> 12 mm)
    env.scene["red_block"].data.root_pos_w[2, 1] += 0.015
    # Env 3: hovering +15 mm above stack (> +8 mm)
    env.scene["red_block"].data.root_pos_w[3, 2] += 0.015
    # Env 4: roof tilted 25 deg (> 10 deg)
    env.scene["red_block"].data.root_quat_w[4:5] = math_mod.quat_mul(
        _quat_x(math.radians(25.0)).unsqueeze(0), env.scene["red_block"].data.root_quat_w[4:5]
    )
    # Env 5: gripper still closed (sum = 0.02 m < 0.065 m)
    env.scene["robot"].data.joint_pos[5, 7:9] = 0.01
    # Env 6: EE still hovering inside roof zone (clearance = 0.01 m < 0.04 m)
    env.scene["ee_frame"].data.target_pos_w[6, 0, 2] -= 0.10
    # Env 7: red block still moving (0.05 m/s >= 0.015 m/s)
    env.scene["red_block"].data.root_lin_vel_w[7, 0] = 0.05

    assert success_mod.house_stacked_instant(env).tolist() == [True, False, False, False, False, False, False, False]


def test_sustained_counter_requires_30_steps_and_resets_cleanly(house_modules):
    success_mod, _, math_mod = house_modules
    env = _make_stacked_env(success_mod, math_mod, n=2)
    green_cfg = SimpleNamespace(name="green_block")
    red_cfg = SimpleNamespace(name="red_block")

    # Run 29 steps: neither env reaches 30 yet
    for _ in range(29):
        env.episode_length_buf += 1
        res = success_mod.house_stacked_sustained(env, green_cfg, red_cfg, settle_steps=30)
        assert res.tolist() == [False, False]

    # Disturb env 1 on step 30 -> env 0 passes, env 1 resets to 0
    env.scene["red_block"].data.root_lin_vel_w[1, 2] = 0.05
    env.episode_length_buf += 1
    res = success_mod.house_stacked_sustained(env, green_cfg, red_cfg, settle_steps=30)
    assert res.tolist() == [True, False]
    assert env._house_assembly_stable_steps.tolist() == [30, 0]

    # Fresh reset signal (episode_length_buf == 1) on env 0 clears its counter
    env.scene["red_block"].data.root_lin_vel_w[1, 2] = 0.0
    env.episode_length_buf[0] = 1
    env.episode_length_buf[1] += 1
    res = success_mod.house_stacked_sustained(env, green_cfg, red_cfg, settle_steps=30)
    assert res.tolist() == [False, False]
    assert env._house_assembly_stable_steps.tolist() == [1, 1]


def test_calls_are_not_steps_and_missing_steps_break_continuity(house_modules):
    s, _, math_mod = house_modules
    env = _make_stacked_env(s, math_mod)
    env.episode_length_buf.zero_()
    assert not s.update_house_stability(env, settle_steps=1).item()
    assert env._house_assembly_stable_steps.item() == 0
    env.episode_length_buf += 1
    for _ in range(30):
        assert not s.update_house_stability(env).item()
    assert env._house_assembly_stable_steps.item() == 1
    for _ in range(28):
        env.episode_length_buf += 1
        assert not s.update_house_stability(env).item()
    assert env._house_assembly_stable_steps.item() == 29
    env.episode_length_buf += 2
    assert not s.update_house_stability(env).item()
    assert env._house_assembly_stable_steps.item() == 1
    for _ in range(29):
        env.episode_length_buf += 1
        s.update_house_stability(env)
    assert s.update_house_stability(env).item()
    assert env._house_assembly_stable_steps.item() == 30


def test_explicit_physics_clock_and_independent_partial_reset(house_modules):
    s, _, math_mod = house_modules
    env = _make_stacked_env(s, math_mod, n=2)
    del env.episode_length_buf
    with pytest.raises(ValueError, match="step_id"):
        s.update_house_stability(env)
    with pytest.raises(ValueError, match="step_id"):
        s.update_house_stability(env, step_id=1.5)
    with pytest.raises(ValueError, match="settle_steps"):
        s.update_house_stability(env, settle_steps=0, step_id=1)
    for tick in range(1, 3):
        assert s.update_house_stability(env, step_id=tick, settle_steps=3).tolist() == [False, False]
    s.reset_stability_counter(env, torch.tensor([0]))
    assert env._house_assembly_stable_steps.tolist() == [0, 2]
    assert s.update_house_stability(env, step_id=torch.tensor([1, 3]), settle_steps=3).tolist() == [False, True]
    assert env._house_assembly_stable_steps.tolist() == [1, 3]
    s.reset_stability_counter(env)
    env.common_step_counter = 42
    assert not s.update_house_stability(env, settle_steps=2).any()
    assert not s.update_house_stability(env, settle_steps=2).any()
    env.common_step_counter += 1
    assert s.update_house_stability(env, settle_steps=2).all()


@pytest.mark.parametrize("missing", ["finger", "duplicate_finger", "robot", "ee_frame", "tcp_name", "tcp_shape"])
def test_missing_release_evidence_is_invalid_even_with_high_hand(house_modules, missing):
    s, _, math_mod = house_modules
    env = _make_stacked_env(s, math_mod)
    if missing == "finger":
        env.scene["robot"].data.joint_names.pop()
    elif missing == "duplicate_finger":
        env.scene["robot"].data.joint_names[0] = "panda_finger_joint1"
    elif missing == "tcp_name":
        env.scene["ee_frame"].data.target_frame_names = ["tool_rightfinger"]
    elif missing == "tcp_shape":
        env.scene["ee_frame"].data.target_pos_w = torch.zeros((1, 0, 3))
    else:
        del env.scene[missing]
    assert not s.house_stacked_instant(env).item()
    assert not s.update_house_stability(env, settle_steps=1).item()
    assert not env._house_assembly_metrics["measurement_valid"].item()
    assert env._house_assembly_measurement_invalid.item()


def test_named_tcp_and_finger_opening_are_observed_not_inferred(house_modules):
    s, _, math_mod = house_modules
    env = _make_stacked_env(s, math_mod, n=2)
    ee = env.scene["ee_frame"].data
    ee.target_pos_w = ee.target_pos_w.repeat(1, 2, 1)
    ee.target_frame_names = ["tool_rightfinger", "end_effector"]
    ee.target_pos_w[0, 0, 2] -= 0.10
    ee.target_pos_w[1, 1, 2] -= 0.10
    assert s.update_house_stability(env, settle_steps=1).tolist() == [True, False]
    m = env._house_assembly_metrics
    assert m["measurement_valid"].all()
    assert m["finger_open_sum_m"].tolist() == pytest.approx([.08, .08])
    assert m["tcp_clearance_m"].tolist() == pytest.approx(
        [.12 - s.RED_HALF_HEIGHT_M, .02 - s.RED_HALF_HEIGHT_M], abs=1e-6
    )
    assert not env._house_assembly_measurement_invalid.any()


def test_bad_measurement_disqualifies_only_that_episode_until_reset(house_modules):
    s, _, math_mod = house_modules
    env = _make_stacked_env(s, math_mod, n=5)
    assert s.update_house_stability(env, settle_steps=1).all()
    bad = [
        (env.scene["ee_frame"].data.target_pos_w[0, 0, 0], torch.nan),
        (env.scene["robot"].data.joint_pos[1, 7], torch.inf),
        (env.scene["red_block"].data.root_lin_vel_w[2, 1], torch.nan),
        (env.scene["green_block"].data.root_quat_w[3, 0], 0.0),
    ]
    original = [item.item() for item, _ in bad]
    for item, value in bad:
        item.fill_(value)
    env.episode_length_buf += 1
    assert s.update_house_stability(env, settle_steps=1).tolist() == [False] * 4 + [True]
    assert env._house_assembly_measurement_invalid.tolist() == [True] * 4 + [False]
    for (item, _), value in zip(bad, original):
        item.fill_(value)
    env.episode_length_buf += 1
    assert s.update_house_stability(env, settle_steps=1).tolist() == [False] * 4 + [True]
    assert env._house_assembly_measurement_valid.all()
    s.reset_stability_counter(env, [0, 2])
    env.episode_length_buf += 1
    env.episode_length_buf[1] = 1
    assert s.update_house_stability(env, settle_steps=1).tolist() == [True, True, True, False, True]
    assert env._house_assembly_stable_steps.tolist() == [1, 1, 1, 0, 4]


def test_seating_rejects_static_gap_penetration_and_tilted_corner(house_modules):
    s, _, math_mod = house_modules
    env = _make_stacked_env(s, math_mod, n=6)
    red = env.scene["red_block"].data
    red.root_pos_w[:, 2] += torch.tensor([0., .0005, -.0005, .007, -.005, 0.])
    # Rotate around the geometric center. The height and original pose tests
    # still pass, but one edge penetrates the bridge by more than 1 mm.
    center = s.object_center_w(red.root_pos_w[5:], red.root_quat_w[5:], s.RED_CENTER_IN_ROOT)
    red.root_quat_w[5:] = math_mod.quat_mul(_quat_x(math.radians(8)).unsqueeze(0), red.root_quat_w[5:])
    red.root_pos_w[5:] = center - math_mod.quat_apply(red.root_quat_w[5:], torch.tensor([s.RED_CENTER_IN_ROOT]))
    m = s.house_stack_metrics(env)
    assert m["measurement_valid"].all()
    assert (m["up_offset_m"] >= s.STACK_DZ_RANGE_M[0]).all() and (m["up_offset_m"] <= s.STACK_DZ_RANGE_M[1]).all()
    assert m["support_gap_m"][3].item() == pytest.approx(.007, abs=1e-6)
    assert m["lowest_gap_m"][5] < -s.MAX_SEATING_GAP_M
    assert s.house_stacked_instant(env).tolist() == [True, True, True, False, False, False]


def test_state_machine_phases_and_shared_success_predicate(house_modules):
    success_mod, sm_mod, math_mod = house_modules
    env = _make_stacked_env(success_mod, math_mod, n=2)
    sm = sm_mod.HouseAssemblyStateMachine(settle_steps=30)
    sm.reset()

    assert sum(sm._events_dt) < 20 * 60  # fits cleanly inside 20 s at 60 Hz
    seen_phases = []
    while not sm.is_episode_done:
        if sm._step_count == (sm_mod.WARMUP_STEPS if sm._event == 0 else 0):
            seen_phases.append(sm._event)
            target_pos, target_quat, gripper, max_delta = sm.compute_phase_target(env)
            assert target_pos.shape == (2, 3)
            assert target_quat.shape == (2, 4)
            assert gripper.shape == (2, 1)
            assert max_delta > 0.0
            # Phase 5 (lower_to_bridge) must align XY with green_block center and use slow delta
            if sm._event == 5:
                green_center = success_mod.object_center_w(
                    env.scene["green_block"].data.root_pos_w,
                    env.scene["green_block"].data.root_quat_w,
                    success_mod.GREEN_CENTER_IN_ROOT,
                )
                assert torch.allclose(target_pos[:, :2], green_center[:, :2], atol=1e-5)
                assert max_delta < sm_mod._MAX_CARTESIAN_DELTA
        sm.pre_step(env)
        env.episode_length_buf += 1
        sm.advance()

    assert seen_phases == list(range(len(sm.PHASE_NAMES)))
    assert sm.check_success(env) is True


@pytest.mark.parametrize(("fault", "error"), [
    (None, None), ("missing", "both cameras"), ("no_aa", "FXAA"), ("tick", "physics clock"),
])
def test_teacher_refreshes_both_first_images_without_stepping(house_modules, fault, error):
    s, sm_mod, math_mod = house_modules
    env = _make_stacked_env(s, math_mod)
    env.episode_length_buf.zero_()
    calls = []
    settings = {} if fault == "no_aa" else {"/rtx/post/aa/op": 2}
    env.sim = SimpleNamespace(get_setting=settings.get,
                              render=lambda: calls.append(("render", env.episode_length_buf.item())))
    env.scene.sensors = {}
    env.obs_buf = {"policy": {}}
    for value, name in enumerate(("front", "wrist"), 1):
        image = torch.zeros((1, 2, 2, 3), dtype=torch.uint8)
        env.obs_buf["policy"][name] = image.clone()

        def update(dt, force_recompute, rgb=image, v=value):
            assert dt == 0 and force_recompute
            calls.append(("read", v))
            rgb.fill_(v)
            if fault == "tick":
                env.episode_length_buf.add_(1)

        env.scene[name] = env.scene.sensors[name] = SimpleNamespace(
            data=SimpleNamespace(output={"rgb": image}), cfg=SimpleNamespace(update_period=1 / 30),
            reset=lambda v=value: calls.append(("reset", v)), update=update)
    if fault == "missing":
        del env.scene.sensors["wrist"]
    if error:
        with pytest.raises(RuntimeError, match=error):
            sm_mod.refresh_first_observation(env)
        return
    sm = sm_mod.HouseAssemblyStateMachine()
    for _ in range(sm_mod.WARMUP_STEPS + 2):
        sm.pre_step(env)
        env.episode_length_buf += 1
        sm.advance()
    assert calls == [("reset", 1), ("reset", 2), ("render", 5), ("read", 1), ("read", 2)]
    for v, name in enumerate(("front", "wrist"), 1):
        cached = env.obs_buf["policy"][name]
        rgb = env.scene[name].data.output["rgb"]
        assert torch.equal(cached, rgb)
        rgb.zero_()
        assert (cached == v).all()


def test_teacher_uses_result_after_last_action_and_ignores_reset_state(house_modules):
    s, sm_mod, math_mod = house_modules
    env = _make_stacked_env(s, math_mod, n=2)
    sm = sm_mod.HouseAssemblyStateMachine(settle_steps=30)
    sm._events_dt = [sm_mod.WARMUP_STEPS + 31]
    sm.reset()
    env.episode_length_buf.zero_()
    # Simulate generate.py: pre_step, env.step, advance, then the last
    # success_mask check without another pre_step. Slot 0 becomes stable
    # only on the final tick. Slot 1 is disturbed on that same tick.
    with torch.inference_mode():
        for step in range(1, sm_mod.WARMUP_STEPS + 32):
            tick = step - sm_mod.WARMUP_STEPS
            sm.pre_step(env)
            if tick == 1:
                assert env._house_assembly_stable_steps.tolist() == [0, 0]
                assert not env._house_assembly_measurement_invalid.any()
            env.episode_length_buf += 1
            env.scene["red_block"].data.root_lin_vel_w[:, 0] = torch.tensor(
                [0.03 if tick == 1 else 0., 0.03 if tick == 31 else 0.]
            )
            sm.advance()
        assert sm.is_episode_done
        assert env._house_assembly_stable_steps.tolist() == [29, 30]
        assert sm.success_mask(env).tolist() == [True, False]
        assert not sm.check_success(env)
        assert env._house_assembly_stable_steps.tolist() == [30, 0]


def test_reset_and_scoring_can_cross_inference_mode_boundary(house_modules):
    s, _, math_mod = house_modules
    env = _make_stacked_env(s, math_mod, n=2)
    with torch.inference_mode():
        s.update_house_stability(env)
    env.episode_length_buf += 1
    assert s.update_house_stability(env, settle_steps=2).all()
    with torch.inference_mode():
        s.update_house_stability(env)
    s.reset_stability_counter(env, [0])
    assert env._house_assembly_stable_steps.tolist() == [0, 2]
    with torch.inference_mode():
        s.update_house_stability(env)
    s.reset_stability_counter(env)
    assert env._house_assembly_stable_steps.tolist() == [0, 0]


def test_zero_step_invalid_sensor_cannot_poison_first_physics_step(house_modules):
    s, _, math_mod = house_modules
    env = _make_stacked_env(s, math_mod, n=2)
    env.episode_length_buf.zero_()
    args = (env, SimpleNamespace(name="green_block"), SimpleNamespace(name="red_block"))
    ee = env.scene.pop("ee_frame")
    assert not s.house_stacked_sustained(*args, settle_steps=1).any()
    assert not env._house_assembly_measurement_invalid.any()
    env.scene["ee_frame"] = ee
    env.episode_length_buf += 1
    assert s.house_stacked_sustained(*args, settle_steps=1).all()


@pytest.mark.parametrize("legacy", [False, True])
def test_teacher_home_prefix_and_recorded_action_schedule(house_modules, legacy):
    s, sm_mod, math_mod = house_modules
    env = _make_stacked_env(s, math_mod, n=2)
    robot = env.scene["robot"]
    robot.is_fixed_base = True
    robot.data.default_joint_pos[:, 1] = math.radians(-34.)
    robot.data.default_joint_pos[1, 0] = 0.05  # verify per-slot defaults are preserved
    writes = []
    robot.write_joint_state_to_sim = lambda **kwargs: writes.append(kwargs)
    env.physics_dt = 1 / 60
    env.sim = SimpleNamespace(step=lambda **kwargs: None)
    env.scene.update = lambda **kwargs: None
    sm = sm_mod.HouseAssemblyStateMachine(legacy_start=legacy)
    sm.setup(env)
    assert len(writes) == 1 and not writes[0]["velocity"].any()
    if legacy:
        assert writes[0]["position"][:, 1].tolist() == pytest.approx([-math.pi / 4] * 2)
        assert writes[0]["position"][:, 0].tolist() == [0., 0.]
    else:
        torch.testing.assert_close(writes[0]["position"], robot.data.default_joint_pos)

    # Capture the IK targets while leaving all scheduling and gripper logic live.
    ik_targets = []
    def capture(_env, pos, quat, grip, max_delta):
        ik_targets.append(pos.clone())
        return torch.cat((torch.zeros(2, 7), grip), dim=1)

    sm._joint_position_franka_action = capture
    sm.reset()
    commands = []
    while not sm.is_episode_done:
        if len(commands) == 5:
            robot.data.body_pos_w[:, 1, 0] += 0.025
        commands.append(sm.get_action(env))
        sm.advance()
    assert len(commands) == 780
    assert sm_mod.WARMUP_STEPS == 5
    assert len(ik_targets) == (780 if legacy else 775)
    if legacy:
        assert not torch.allclose(ik_targets[0], robot.data.body_pos_w[:, 1])
    else:
        for a in commands[:5]:
            torch.testing.assert_close(a[:, :7], robot.data.default_joint_pos[:, :7])
            assert (a[:, 7] == 1).all()
        torch.testing.assert_close(ik_targets[0], robot.data.body_pos_w[:, 1])
        sm.reset()
        torch.testing.assert_close(sm.get_action(env), commands[0])
    recorded = torch.stack(commands[5:])
    assert recorded.shape == (775, 2, 8)
    assert (recorded[:215, :, 7] == 1).all()
    assert (recorded[215:640, :, 7] == -1).all()
    assert (recorded[640:, :, 7] == 1).all()
