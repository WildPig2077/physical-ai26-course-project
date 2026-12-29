"""The supported-placement report cannot overwrite strict House Assembly results."""
import numpy as np
import pytest

from scripts.diagnostics.house_replay_data import CONTACTS, MEASURES
from scripts.diagnostics.house_righting import completion


def example(n=31):
    t = {name:np.zeros(n) for name in MEASURES}
    t.update(step=np.arange(n), measurement_valid=np.ones(n), contact_order=np.array(CONTACTS),
             contacts=np.tile([.5, 1., 0., 0., 0., 0., 0.], (n,1)), pair_N=np.zeros((n,11,17,3)))
    t["up_offset_m"][:] = .036955
    t["finger_open_sum_m"][:] = .08
    t["tcp_clearance_m"][:] = .1
    for part in ("green","red"):
        t[part+"_position"] = np.zeros((n,3))
        t[part+"_center_m"] = np.zeros((n,3))
        t[part+"_quat_wxyz"] = np.tile([1.,0.,0.,0.],(n,1))
    return t


@pytest.mark.parametrize("part", ["green","red"])
def test_complete_but_exact_speed_limit_stays_a_strict_failure(part):
    t = example()
    t[part+"_speed_m_s"][1] = .015
    result = completion.measure(t, stacked=False)
    assert result["placed"] == result["speed_only"] == result[part+"_over_ticks"] == 1
    assert result["placed_step"] == result["placed_first_step"] == 30
    assert result["pose_check"] == 1
    assert t[part+"_speed_m_s"][1] == .015
    with pytest.raises(ValueError, match="strict"):
        completion.measure(t, stacked=True)


@pytest.mark.parametrize("name,value", [
    ("span_offset_m", .0151), ("thick_offset_m", -.0121), ("up_offset_m", .047),
    ("support_gap_m", .0011), ("lowest_gap_m", -.0011), ("red_tilt_deg", 11),
    ("green_tilt_deg", 12), ("yaw_align_deg", 16), ("finger_open_sum_m", .064),
    ("tcp_clearance_m", .039),
])
def test_every_other_gate_remains_required_in_all_30_steps(name,value):
    t = example()
    t[name][1] = value
    m = completion.measure(t,stacked=False)
    assert m["placed"] == m["speed_only"] == m["geometry_30"] == 0
    assert m["placed_step"] is None and m["red_span_mm"] is None


@pytest.mark.parametrize("column",range(6))
def test_force_check_remains_separate_from_the_original_score(column):
    t = example()
    t["contacts"][22,column] = 0. if column < 2 else .1
    m = completion.measure(t, stacked=True)
    assert m["geometry_30"] == 1 and m["placed"] == m["speed_only"] == 0


def test_hand_contact_or_late_loss_of_support_invalidates_earlier_hold():
    t = example(61)
    t["red_speed_m_s"][:] = .020
    t["pair_N"][31,8,2,2] = -.01
    m = completion.measure(t, stacked=False)
    assert m["placed_first_step"] == 30 and m["placed_step"] is None and m["placed"] == 0
    t = example(62)
    t["red_speed_m_s"][:] = .020
    t["pair_N"][31,8,2,2] = -.01
    m = completion.measure(t, stacked=False)
    assert m["placed_first_step"] == 30 and m["placed_step"] == 61 and m["placed"] == 1


def test_marker_path_detects_return_motion_and_rotation_is_sign_invariant():
    t = example()
    t["red_position"][::2,0] = t["red_center_m"][::2,0] = .0001
    t["red_quat_wxyz"][::2] *= -1
    m = completion.measure(t, stacked=True)
    assert m["placed"] and not m["speed_only"] and not m["pose_check"]
    assert m["red_span_mm"] == pytest.approx(.1)
    assert m["red_span_deg"] == 0.
    assert m["marker_path_mm"] == pytest.approx(3.)


@pytest.mark.parametrize("wrong",["clock","map","unknown","nonfinite","support","samples","valid"])
def test_incomplete_or_inconsistent_evidence_is_rejected(wrong):
    t = example()
    if wrong=="clock":
        t["step"][2] = 1
    elif wrong=="map":
        t["contact_order"] = t["contact_order"][::-1]
    elif wrong=="unknown":
        t["pair_N"] = t["pair_N"][:,:10]
    elif wrong=="nonfinite":
        t["red_center_m"][1,1] = np.nan
    elif wrong=="support":
        del t["contacts"]
    elif wrong=="samples":
        t = example(30)
    elif wrong=="valid":
        t["measurement_valid"][1] = 0
    with pytest.raises(ValueError):
        completion.measure(t, stacked=True)


def test_pair_denominators_preserve_strict_and_supported_results():
    rows = []
    for i, (a,b) in enumerate(((0,0),(0,1),(1,0),(1,1))):
        rows.append(dict(index=i, before_placed=a, after_placed=b, before_stacked=a,
                         after_stacked=0, before_speed_only=0, after_speed_only=b,
                         before_pose_check=a, after_pose_check=0))
    report = completion.summarize(rows)
    assert report["gained"] == [1] and report["lost"] == [2]
    assert report["both"] == [3] and report["neither"] == [0]
    assert report["after"]["stacked"] == [] and report["after"]["speed_only"] == [1,3]
