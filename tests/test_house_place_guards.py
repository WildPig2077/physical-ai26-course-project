"""Deterministic 60 Hz placement checks. No checkpoint or simulator is required."""
import numpy as np
import pytest

from scripts.diagnostics import house_yaw_commands as yaw
from scripts.diagnostics.house_righting import audit, place_trim as trim, release_guard as release


def joints(z_mm=0., x_mm=0., width_mm=30.):
    arm = np.array([[-.35, .36, .23, -2.1, -.12, 2.44, 1.09]])
    position, rotation = yaw.arm.forward(arm)
    position += [0, -x_mm/1000, z_mm/1000]
    return np.r_[yaw.arm.decode(arm, position, rotation)[0], width_mm/2000, width_mm/2000]


@pytest.fixture
def plan():
    # Close on 216, open on 641, first upward target on 653. Steps are one-based.
    cmd = np.tile(np.r_[joints()[:7], 1.], (775, 1)).astype(np.float32)
    cmd[215:640, 7] = -1
    for i in range(12):
        cmd[640+i, :7] = joints(z_mm=-.04*(i+1))[:7]
    cmd[652:, :7] = joints(z_mm=-.42)[:7]
    return cmd


def pickup(gap_mm=8.):
    return np.tile(joints(z_mm=-38.554-gap_mm), (8, 1))


@pytest.mark.parametrize("dx,applied", [(0., False), (.52, False), (.54, True), (-2.5, True)])
def test_horizontal_brake_preserves_height_rotation_grip_and_rate(plan, dx, applied):
    original = plan.copy()
    out, info = trim.adjust(plan, joints(), joints(x_mm=dx))
    np.testing.assert_array_equal(plan, original)
    assert not np.shares_memory(out, plan) and info["applied"] is applied
    assert out.shape == (775, 8) and out.dtype == np.float32
    np.testing.assert_array_equal(out[:, 7], plan[:, 7])
    if not applied:
        np.testing.assert_array_equal(out, plan)
        return
    np.testing.assert_array_equal(np.flatnonzero((out != plan).any(axis=1))+1, np.arange(629, 640))
    a, _, ra, _ = yaw._geometry(plan[:, :7].astype(float))
    b, _, rb, _ = yaw._geometry(out[:, :7].astype(float))
    delta = 1000*(b-a)
    assert delta[633, 0] == pytest.approx(-np.clip(3*dx, -3.164, 3.164), abs=.001)
    assert np.max(np.linalg.norm(delta, axis=1)) <= 3.165
    np.testing.assert_allclose(delta[:, 2], 0., atol=.001)
    np.testing.assert_allclose(ra, rb, atol=1e-5, rtol=0.)
    assert (np.abs(np.diff(out[:, :7], axis=0))*60 <= yaw.RATES).all()


def test_subtract_commanded_motion_and_veto_unsafe_brake(plan):
    plan[627, :7] = joints(x_mm=1.)[:7]
    out, info = trim.adjust(plan, joints()[:7], plan[627, :7])
    assert info["reason"] == "within_margin" and np.array_equal(out, plan)
    plan[632, 0] += .2
    out, info = trim.adjust(plan, joints(), joints(x_mm=2.))
    assert info["reason"] == "command_guard" and np.array_equal(out, plan)


@pytest.mark.parametrize("brake", [False, True])
def test_only_one_intervention_and_six_open_ticks_before_rise(plan, brake):
    original = plan.copy()
    arm, first = trim.adjust(plan, joints(), joints(x_mm=float(brake)))
    out, second = release.adjust(arm, pickup(), joints(2.), joints(), trim_applied=first["applied"])
    assert first["applied"] is brake and second["applied"] is not brake
    assert out.shape == (775, 8) and out.dtype == np.float32 and not np.shares_memory(out, arm)
    np.testing.assert_array_equal(plan, original)
    np.testing.assert_array_equal(out[:, :7], arm[:, :7])
    if brake:
        assert second["reason"] == "prior_brake" and second["open_step"] == 641
        np.testing.assert_array_equal(out, arm)
    else:
        assert second["open_step"] == 647 and second["delay_steps"] == 6
        np.testing.assert_array_equal(np.flatnonzero(out[:, 7] != plan[:, 7])+1, np.arange(641, 647))
        assert (out[640:646, 7] == -1).all() and (out[646:652, 7] == 1).all()


def test_first_width_event_in_last_uninterrupted_close(plan):
    history = pickup()
    plan[214:217, 7] = [-1, 1, -1]  # Earlier width crossing belongs to a pre-grasp pulse.
    history[2, 7:] = .018
    history[3, 7:] = 35.390/2000
    history[4:, :7] = joints()[:7]
    _, info = release.adjust(plan, history, joints(2.), joints(), trim_applied=False)
    assert info["pickup_step"] == 218 and info["applied"]
    history[:, 7:] = .018
    out, info = release.adjust(plan, history, joints(2.), joints(), trim_applied=False)
    assert info["pickup_step"] is None and info["reason"] == "no_width_event"
    np.testing.assert_array_equal(out, plan)
    history[-1] = joints(-46.554)
    _, info = release.adjust(plan, history, joints(2.), joints(), trim_applied=False)
    assert info["pickup_step"] == 222 and info["applied"]


@pytest.mark.parametrize("gap,drop,width,reason", [
    (5.24, .5, 30., "no_saturation"), (5.26, .5, 30., "saturated_delay"),
    (8., 0., 30., "descent_guard"), (8., -.2, 30., "descent_guard"),
    (10., 1.01, 30., "descent_guard"), (8., .5, 19., "grasp_guard"),
    (8., .5, 46., "grasp_guard"), (8., .5, 20., "saturated_delay"),
    (8., .5, 45., "saturated_delay"),
])
def test_gap_descent_and_grasp_boundaries(plan, gap, drop, width, reason):
    out, info = release.adjust(plan, pickup(gap), joints(4*drop), joints(width_mm=width), trim_applied=False)
    assert info["reason"] == reason
    assert np.array_equal(out, plan) == (reason != "saturated_delay")


@pytest.mark.parametrize("index", [643, 652])
def test_early_or_missing_withdrawal_veto(plan, index):
    plan[index, :7] = joints(z_mm=1. if index == 643 else -1.)[:7]
    out, info = release.adjust(plan, pickup(), joints(2.), joints(), trim_applied=False)
    assert info["reason"] == "withdrawal_guard" and np.array_equal(out, plan)


def test_reject_invalid_commands_and_observations(plan):
    invalid = plan.copy()
    invalid[640, 7] = -1
    missing = plan.copy()
    missing[639, 0] = np.nan
    for cmd in (plan[:-1], plan[:, :-1], plan.astype(float), invalid, missing):
        with pytest.raises(ValueError):
            trim.adjust(cmd, joints(), joints())
        with pytest.raises(ValueError):
            release.adjust(cmd, pickup(), joints(2.), joints(), trim_applied=False)
    bad = pickup()
    bad[0, 0] = np.nan
    for sample in (bad[0], joints()[:-1]):
        with pytest.raises(ValueError):
            trim.adjust(plan, sample, joints())
        with pytest.raises(ValueError):
            release.adjust(plan, pickup(), joints(2.), sample, trim_applied=False)
    for history, applied in ((bad, False), (pickup()[1:], False), (pickup(), 1)):
        with pytest.raises(ValueError):
            release.adjust(plan, history, joints(2.), joints(), trim_applied=applied)


def test_audit_rejects_changed_release_log(plan):
    _, info = release.adjust(plan, pickup(), joints(2.), joints(), trim_applied=False)
    audit.same_info(info.copy(), info, "release timing")
    for key, value in (("pickup_step", None), ("applied", 1), ("delay_steps", 5)):
        with pytest.raises(ValueError):
            audit.same_info(dict(info, **{key: value}), info, "release timing")


@pytest.mark.parametrize("stop", [1068, 1069, 1080, 1081, 1200])
def test_audit_checks_the_completed_step_before_each_intervention(plan, stop, monkeypatch):
    # Replay the handoff from a synthetic v4 plan. No object labels enter either guard.
    q = np.tile(joints(), (stop+1, 1))
    q[655:663] = pickup()
    if stop >= 1076:
        q[1076] = joints(2.)
    after = dict(ok=False, reason="upright_more_likely")
    row = dict(new_cameras={"front": {}}, after=after, input={"red_yaw_deg": 0.},
               kind="vision", steps=stop, grasp_guard={}, alarms=[], followup_plan=dict(ok=True, violations=[]),
               planned_followup=True, executed_followup=True, stacked=False, termination="stack_timeout")
    monkeypatch.setattr(audit, "estimate", lambda image, cal: after)
    monkeypatch.setattr(audit.grasp_dwell, "plan", lambda *args: (
        dict(red=None, green=None), plan, row["followup_plan"], {}))
    cmd = plan.copy()
    if stop > 1068:
        cmd, row["place_trim"] = trim.adjust(plan, q[1064], q[1068])
    if stop > 1080:
        cmd, row["place_delay"] = release.adjust(cmd, q[655:663], q[1076], q[1080], trim_applied=False)
    trace = dict(joint_pos=q, followup=cmd, action=np.vstack([np.zeros((440, 8)), cmd[:stop-440]]))
    audit.handoff(row, trace, None, None, dict(ok=True), True, recovery=True)
    if stop > 1080:
        row["place_delay"]["pickup_step"] = 222  # The first continuous close crossed on 216.
    else:
        row["place_delay"] = {}
    with pytest.raises(ValueError):
        audit.handoff(row, trace, None, None, dict(ok=True), True, recovery=True)


@pytest.mark.parametrize("gap,ticks", [
    (2.00, 0), (2.25, 0), (2.26, 1), (2.75, 1), (2.76, 2), (3.25, 2), (3.26, 3),
    (3.75, 3), (3.76, 4), (4.25, 4), (4.26, 0), (8., 0),
])
def test_micro_delay_uses_nearest_tick_and_rejects_longer_waits(gap, ticks):
    # Falling at 0.5 mm per tick. Half-tick ties open earlier.
    assert release._micro_delay(gap, .5) == ticks


@pytest.mark.parametrize("gap,ticks", [(1., 0), (2.4, 1), (3., 2), (3.5, 3), (4., 4), (4.6, 0), (8., 0)])
def test_braked_release_can_change_only_the_next_four_grip_targets(plan, gap, ticks):
    arm, brake = trim.adjust(plan, joints(), joints(x_mm=.8))
    original = arm.copy()
    out, info = release.adjust(arm, pickup(gap), joints(2.), joints(), trim_applied=brake["applied"], micro=True)
    assert info["trim_applied"] and info["applied"] is bool(ticks)
    assert info["reason"] == ("micro_delay" if ticks else "prior_brake")
    assert info["delay_steps"] == ticks and info["open_step"] == 641+ticks
    assert info["predicted_gap_mm"] == pytest.approx(gap-.5*ticks, abs=.001)
    assert out.shape == arm.shape and out.dtype == arm.dtype and not np.shares_memory(out, arm)
    np.testing.assert_array_equal(arm, original)
    np.testing.assert_array_equal(out[:, :7], original[:, :7])
    np.testing.assert_array_equal(np.flatnonzero(out[:, 7] != original[:, 7]), np.arange(640, 640+ticks))


@pytest.mark.parametrize("reject", ["missing", "grasp", "flat", "rise", "too_fast", "target_hold", "withdrawal"])
def test_micro_delay_keeps_prior_brake_for_invalid_descent_or_pickup(plan, reject):
    history, earlier, now = pickup(3.), joints(2.), joints()
    if reject == "missing":
        history[:, 7:] = .018
    elif reject == "grasp":
        now = joints(width_mm=18.)
    elif reject in ("flat", "rise", "too_fast"):
        earlier = joints({"flat": 0., "rise": -.2, "too_fast": 4.5}[reject])
    elif reject == "target_hold":
        plan[640] = plan[639]
        plan[640, 7] = 1
    else:
        plan[648, :7] = joints(1.)[:7]
    out, info = release.adjust(plan, history, earlier, now, trim_applied=True, micro=True)
    assert info["reason"] == "prior_brake" and not info["applied"]
    assert info["delay_steps"] == 0 and info["open_step"] == 641
    np.testing.assert_array_equal(out, plan)


def test_micro_requires_explicit_boolean_and_is_off_by_default(plan):
    args = (plan, pickup(3.), joints(2.), joints())
    frozen, info = release.adjust(*args, trim_applied=True)
    assert info["reason"] == "prior_brake" and np.array_equal(frozen, plan)
    with pytest.raises(ValueError):
        release.adjust(*args, trim_applied=True, micro=1)
    for gap in (3., 8.):
        args = (plan, pickup(gap), joints(2.), joints())
        original, record = release.adjust(*args, trim_applied=False)
        candidate, log = release.adjust(*args, trim_applied=False, micro=True)
        assert np.array_equal(original, candidate) and log == record
