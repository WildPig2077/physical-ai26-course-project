"""Independent trajectory controls for the experimental stillness test, CPU only."""
from __future__ import annotations

import numpy as np
import pytest

from scripts.advanced.house_stability_probe import probe
from scripts.diagnostics.house_replay_data import CONTACTS, MEASURES


def stationary(n=31):
    """Paired observations. Entry 0 is a pose, not a scored command."""
    t = {key: np.zeros(n) for key in MEASURES}
    t["step"] = np.arange(n)
    t["measurement_valid"][:] = 1
    t["up_offset_m"][:] = .036955
    t["finger_open_sum_m"][:] = .08
    t["tcp_clearance_m"][:] = .1
    for key, q in (("green", [.697919, -.113615, .697919, -.113615]),
                   ("red", [.270598, -.270598, .653281, .653281])):
        t[key + "_position"] = np.zeros((n, 3))
        t[key + "_quat_wxyz"] = np.tile(q, (n, 1))
    t["contacts"] = np.tile([.981, 1.962, 0., 0., 0., 0., 0.], (n, 1))
    return t


def translate(t, x_mm, *, both=False):
    """Prescribe observed X positions with finite-difference velocities."""
    x = np.asarray(x_mm) / 1000
    t["red_position"][:, 0] += x
    t["red_speed_m_s"][1:] = np.abs(np.diff(x)) * 60
    if both:
        t["green_position"][:, 0] += x
        t["green_speed_m_s"][:] = t["red_speed_m_s"]
    else:
        t["span_offset_m"][:] = x
        t["planar_error_m"][:] = np.abs(x)
    return t


def controls():
    x = np.arange(31)
    yield "rest", stationary()
    t = stationary()
    t["red_speed_m_s"][15] = .02
    yield "speed_only_spike", t
    yield "drift_1mm_s", translate(stationary(), x/60)
    yield "drift_0.45mm_s", translate(stationary(), .45*x/60)
    yield "both_drift", translate(stationary(), x/60, both=True)
    yield "out_and_back", translate(stationary(), np.minimum(x, 30-x)/20)
    yield "vibration_0.06mm_15hz", translate(stationary(), .06*np.sin(np.pi*x/2))
    yield "vibration_0.01mm_15hz", translate(stationary(), .01*np.sin(np.pi*x/2))
    yield "first_step_slip", translate(stationary(), .4*(x > 0))
    yield "last_step_slip", translate(stationary(), .4*(x == 30))
    for key, value, label in [
        ("green_tilt_deg", 11., "tilt"), ("yaw_align_deg", 16., "yaw"),
        ("support_gap_m", .0012, "floating"), ("lowest_gap_m", -.0012, "penetration"),
        ("finger_open_sum_m", .04, "gripping"), ("tcp_clearance_m", .03, "tcp_too_close"),
    ]:
        t = stationary()
        t[key][12] = value
        yield label, t
    for channel, value, label in [
        (0, 0., "no_roof_support"), (1, 0., "no_table_support"), (2, .1, "roof_on_table"),
        (3, .1, "finger_on_roof"), (5, .1, "finger_on_bridge"),
    ]:
        t = stationary()
        t["contacts"][14, channel] = value
        yield label, t


def test_boundary_controls_and_known_limits():
    cases = {name: probe(t) for name, t in controls()}
    assert cases["rest"]["shadow"][-1] and cases["rest"]["original"][-1]
    assert cases["speed_only_spike"]["shadow"][-1] and not cases["speed_only_spike"]["original"][-1]
    for name in ("drift_1mm_s", "both_drift", "out_and_back", "vibration_0.06mm_15hz"):
        assert cases[name]["original"][-1] and not cases[name]["shadow"][-1]
    assert cases["vibration_0.06mm_15hz"]["envelope"][-1]
    # These two are known sub-threshold motions. A 0.5 s pass is not evidence
    # of indefinite rest and cannot exclude all low-amplitude oscillations.
    for name in ("drift_0.45mm_s", "vibration_0.01mm_15hz"):
        assert cases[name]["shadow"][-1]
    for name in ("first_step_slip", "last_step_slip", "tilt", "yaw", "floating",
                 "penetration", "gripping", "tcp_too_close"):
        assert not cases[name]["shadow"][-1] and not cases[name]["original"][-1]
    for name in ("no_roof_support", "no_table_support", "roof_on_table", "finger_on_roof", "finger_on_bridge"):
        assert cases[name]["shadow"][-1] and not cases[name]["supported"][-1]


def test_window_uses_all_30_intervals_and_does_not_look_ahead():
    t = stationary(64)
    # Entry pose participates in motion only. It cannot start a scoring streak.
    t["tcp_clearance_m"][0] = 0.
    t["contacts"][0, 1] = 0.
    t["red_position"][31:, 0] = .0004
    result = probe(t)
    assert np.flatnonzero(result["shadow"]).tolist() == [30, 61, 62, 63]
    assert result["supported"][30] and result["original"][30]
    assert np.isnan(result["diameter_mm"][:30]).all()
    assert result["path_mm"][31] == pytest.approx(.4)
    assert result["path_mm"][60] == pytest.approx(.4)
    assert result["path_mm"][61] == pytest.approx(0.)
    short = probe({name: value[:31] for name, value in t.items()})
    for k in result:
        np.testing.assert_allclose(short[k], result[k][:31])


def test_replay_and_paired_records_agree_on_shared_observations():
    t = translate(stationary(73), .02*np.cos(np.arange(73)/2))
    paired = probe(t)
    raw = {key: value[1:] for key, value in t.items()}
    for key in ("red", "green"):
        raw[key + "_block"] = np.column_stack((raw.pop(key + "_position"),
                                                raw.pop(key + "_quat_wxyz"), np.zeros((72, 6))))
    raw.update(zip(CONTACTS, raw.pop("contacts").T, strict=True))
    replay = probe(raw)
    assert replay["original"][29] and not replay["shadow"][29]
    for k in paired:
        np.testing.assert_allclose(paired[k][31:], replay[k][30:])
    for key in CONTACTS:
        del raw[key]
    assert probe(raw)["supported"] is None


def test_rotating_in_place_and_quaternion_sign_changes():
    t = stationary()
    t["red_quat_wxyz"][::2] *= -1
    assert probe(t)["shadow"][-1]
    for name in ("red", "green"):
        t = stationary()
        q = t[name + "_quat_wxyz"]
        angle = np.linspace(0., np.deg2rad(2.), 31) / 2
        z, w = np.sin(angle), np.cos(angle)
        a, b, c, d = q[0]
        q[:] = np.column_stack((w*a-z*d, w*b-z*c, w*c+z*b, w*d+z*a))
        assert not probe(t)["shadow"][-1]


def test_motion_uses_one_point_for_the_whole_path_and_all_pairs():
    from scripts.advanced.house_stability_probe import _motion

    p = np.random.default_rng(1).normal(size=(52, 4, 3))
    diameter, path = _motion(p)
    for j in range(30, 52):
        block = p[j-30:j+1]
        expected = np.linalg.norm(block[:, None]-block[None], axis=-1).max()
        assert diameter[j] == pytest.approx(expected)
        assert path[j] == pytest.approx(np.linalg.norm(np.diff(block, axis=0), axis=-1).sum(0).max())


@pytest.mark.parametrize("n", [1, 2, 29, 30])
def test_short_episodes_are_never_sustained(n):
    m = probe(stationary(n))
    for name in ("original", "supported", "shadow", "envelope"):
        assert not m[name].any()


@pytest.mark.parametrize("bad", ["gap", "duplicate", "restarted", "missing_metric", "missing_pose", "bad_pose",
                                 "measurement", "reset", "invalid_force", "missing_force", "speed", "clock"])
def test_invalid_or_ambiguous_evidence_raises(bad):
    t = stationary()
    if bad == "gap":
        t["step"][15:] += 1
    elif bad == "duplicate":
        t["step"][16] = 15
    elif bad == "restarted":
        t["episode_step"] = t["step"] % 20
    elif bad == "missing_metric":
        del t["tcp_clearance_m"]
    elif bad == "missing_pose":
        del t["green_position"]
    elif bad == "bad_pose":
        t["red_quat_wxyz"][15] = 0.
    elif bad == "measurement":
        t["measurement_valid"][1] = 0
    elif bad == "reset":
        t["done"] = t["step"] == 13
    elif bad == "invalid_force":
        t["contacts"][20, 2] = np.nan
    elif bad == "missing_force":
        t["contacts"] = t["contacts"][:, :-1]
    elif bad == "speed":
        t["red_speed_m_s"][1] = -.01
    else:
        t["step_dt_s"] = 1/30
    with pytest.raises(ValueError):
        probe(t)
