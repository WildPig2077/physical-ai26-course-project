"""Force attribution tests independent of Isaac Sim and any private run."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting import strict_contacts as sc


def episode(n=440, *, slide=False, first=174, second=322, pushed=True):
    row = dict(steps=n, executed_followup=n > 440, push_started=pushed, alarms=[],
               gate=dict(step=second if slide else first, passed=pushed),
               plan=dict(ok=True, active="right"), righting=dict(passed=pushed))
    if slide:
        row["reposition"] = dict(started=True, gate=dict(step=first, passed=True),
                                 first=dict(ok=True, active="left"))
    t = dict(sensor_names=sc.LINKS, target_names=sc.TARGETS, contact_order=sc.CONTACTS,
             step=np.arange(n+1), step_dt_s=np.array(1/60), pair_N=np.zeros((n+1, 11, 17, 3)),
             contacts=np.zeros((n+1, 7)), roof_bridge_norm_N=np.zeros(n+1),
             table_count=np.zeros((n+1, 2), int), table_patch=np.zeros((n+1, 2, 32, 8)))
    return row, t


@pytest.mark.parametrize("link,col,name", [(9, 2, "passive_roof"), (8, 2, "palm_roof"),
                                            (4, 2, "arm_roof"), (10, 1, "bridge"),
                                            (2, 0, "table"), (1, 5, "wall"), (3, 16, "self")])
def test_previous_blind_spots(link, col, name):
    row, t = episode()
    t["pair_N"][220, link, col, :2] = [.3, -.4]
    result = sc.classify(row, t)
    assert result["prefix_"+name+"_N"] == pytest.approx(.5)
    assert result["post_gate_hazard_first"] == 220
    assert result["post_gate_unreported_ticks"] == 1
    assert result["strict_clean_push_righted"] == 0
    row["alarms"] = [[220, 0., 0., .5], [220, 0., 0., .5]]
    changed = sc.classify(row, t)
    assert changed["post_gate_alarm_ticks"] == 1 and not changed["post_gate_unreported_ticks"]


def test_gate_sample_and_idle_are_not_push_steps():
    row, t = episode()
    t["pair_N"][[0, 174, 175, 420, 421, 440], 10, 2, 1] = 1.
    r = sc.classify(row, t)
    assert r["prefix_outside_roof_first"] == 174 and r["prefix_outside_roof_ticks"] == 3
    assert r["post_gate_hazard_first"] == 421 and r["post_gate_hazard_ticks"] == 2
    assert r["prefix_passive_roof_ticks"] == 0


@pytest.mark.parametrize("first,second", [(174, 322), (192, 340)])
def test_dual_permits_different_fingers_only_in_their_own_windows(first, second):
    row, t = episode(slide=True, first=first, second=second)
    t["pair_N"][[first+1, first+60], 9, 2, 0] = 1.
    t["pair_N"][[second+1, 440], 10, 2, 0] = 1.
    assert sc.classify(row, t)["strict_clean_push_righted"] == 1
    t["pair_N"][[first+61, second, second+1], 9, 2, 0] = 1.
    t["pair_N"][first+1, 10, 2, 0] = 1.
    r = sc.classify(row, t)
    assert r["prefix_passive_roof_ticks"] == r["prefix_outside_roof_ticks"] == 2
    assert r["post_gate_unreported_ticks"] == 4
    slide = row.pop("reposition")
    row.update(slide_plan=slide["first"], slide_started=True, slide_gate=slide["gate"])
    assert sc.classify(row, t) == r


def test_v4_allows_bilateral_grasp_and_support_not_palm_or_bridge():
    row, t = episode(445)
    t["pair_N"][441:, 9:11, 2, 0] = 1.
    t["roof_bridge_norm_N"][441:] = 1.
    t["pair_N"][442, 8, 2, 1] = .05
    t["contacts"][443, 5] = .001
    t["table_count"][441:444, 0] = 2
    t["table_patch"][443, 0, 1, 0] = -.06
    r = sc.classify(row, t)
    assert r["strict_clean_push_righted"] == 1 and not r["prefix_hazard_ticks"]
    assert r["v4_zero_force_table_ticks"] == 2 and r["v4_table_N"] == .06
    assert r["v4_palm_roof_first"] == 442 and r["v4_bridge_first"] == 443
    assert r["v4_hazard_ticks"] == 2


def test_denied_gate_and_absent_v4_are_not_observed_zeros():
    row, t = episode(pushed=False)
    t["pair_N"][220, 10, 2, 0] = 1.
    t["roof_bridge_norm_N"][240] = .01
    r = sc.classify(row, t)
    assert r["prefix_outside_roof_ticks"] == 1 and r["prefix_hazard_ticks"] == 2
    assert r["post_gate_hazard_ticks"] is None and r["v4_bridge_N"] is None
    assert r["prefix_passive_roof_ticks"] is None
    assert not r["strict_clean_push_righted"]
    row["gate"] = {}
    assert sc.classify(row, t) == r


def test_second_refusal_and_never_started_slide():
    row, t = episode(slide=True, pushed=False)
    row.update(gate={}, plan={"ok": False})
    t["contacts"][194, 3] = 1.
    t["contacts"][365, 4] = 1.
    r = sc.classify(row, t)
    assert r["post_gate_hazard_first"] == 365 and r["strict_clean_push_righted"] == 0
    row["reposition"].update(started=False, gate=dict(step=192, passed=False))
    r = sc.classify(row, t)
    assert r["prefix_hazard_ticks"] == 2 and r["post_gate_alarm_ticks"] is None


@pytest.mark.parametrize("fault", ["mask", "clock", "sensor", "saturation", "missing", "gate"])
def test_no_unsafe_defaults(fault):
    row, t = episode()
    if fault == "mask":
        t["pair_N"][200, 7, 1, 0] = np.nan
    if fault == "clock":
        t["step"][200] = 201
    if fault == "sensor":
        t["target_names"] = sc.TARGETS[::-1]
    if fault == "saturation":
        t["table_count"][170, 0] = 32
    if fault == "missing":
        t.pop("contacts")
    if fault == "gate":
        row["gate"]["step"] = 193
    with pytest.raises((ValueError, KeyError)):
        sc.classify(row, t)
