"""CPU-only checks for the development recovery event clock."""
from __future__ import annotations

import numpy as np
import pytest

from scripts.diagnostics.house_righting import recover_events as ev


def dual(first=185, last=352):
    row = dict(reposition=dict(first=dict(active="left",push_dir_xy=[1.,0.]),
                               gate=dict(step=177,passed=True)),
               gate=dict(step=322,passed=True), plan=dict(active="right",push_dir_xy=[-1.,0.]))
    fields = dict(gate_step=322, pushed=1, first_touch=last)
    trace = dict(joint_pos=np.zeros((441,9)), commands=np.zeros((440,8)),
                 nominal_arm=np.zeros((440,7)), contacts=np.zeros((441,7)),
                 red_quat_wxyz=np.tile([1.,0.,0.,0.],(441,1)),
                 red_center_m=np.zeros((441,3)), measured_finger_mm=np.zeros((441,6)),
                 link_pos_m=np.zeros((441,11,3)))
    trace["link_pos_m"][:,8,0] = np.arange(441)/1000
    trace["contacts"][first,3] = 7.
    if last is not None:
        trace["contacts"][last,4] = 5.
    return row, trace, fields


def test_each_leg_uses_its_own_finger_and_axis():
    row,t,f = dual()
    rows = list(ev.events(row,t,f,{174,177,322}))
    gates = [r for r in rows if r["own_decision"]]
    assert [(g["active"],g["step"],g["passed_here"]) for g in gates]==[
        ("left",177,1),("right",322,1)]
    assert [g["measured_forward_mm_s"] for g in gates]==pytest.approx([60.,-60.])
    hits = [r for r in rows if r["touch_offset"]==0]
    assert [(a["phase"],a["step"],a["active_normal_N"]) for a in hits]==[
        ("reposition",185,7.),("main",352,5.)]
    assert f["reposition_first_touch"]==185 and f["first_touch"]==352
    assert f["reposition_touch_samples"]==f["main_touch_samples"]==5


@pytest.mark.parametrize("first,last,count",[(251,439,4),(252,440,3)])
def test_truncated_windows_do_not_cross_phase(first,last,count):
    row,t,f = dual(first,last)
    events = list(ev.events(row,t,f,{177,322}))
    for name,limit in (("reposition",252),("main",440)):
        window = [r for r in events if r["phase"]==name and r["event"]=="touch"]
        assert [r["step"] for r in window]==list(range(limit-count+1,limit+1))
        assert all(r["window_complete"]==0 and r["window_samples"]==count for r in window)


def test_cancellation_does_not_invent_a_second_decision_or_contact():
    row,t,f = dual(last=None)
    row["reposition"]["gate"]["passed"] = False
    row.update(gate={},plan={"ok":False})
    f.update(gate_step=None,pushed=0)
    events = list(ev.events(row,t,f,{174,177,322}))
    assert len(events)==3 and not any(a["passed_here"] for a in events)
    assert f["reposition_first_touch"] is None and f["main_window_complete"] is None
    assert events[-1]["active"] is None and events[-1]["measured_forward_mm_s"] is None


def test_reject_inconsistent_main_touch_and_wrong_order():
    row,t,f = dual()
    f["first_touch"] = 185
    with pytest.raises(ValueError,match="main gate"):
        list(ev.events(row,t,f,{177,322}))
    data = {56:None,57:None}
    for indices in (None,[57,56],[56],[56,56]):
        with pytest.raises(ValueError,match="pairs"):
            ev.compare(data,data,indices)


def test_ordinary_arm_keeps_original_metrics_and_events():
    row,t,f = dual()
    row.pop("reposition")
    f.update(finger="right")
    before, after = f.copy(), f.copy()
    old = list(ev.gate.events(row,t,before,[174,322]))
    new = list(ev.events(row,t,after,{174,322}))
    assert [{k:r[k] for k in old[0]} for r in new]==old
    assert all(before[k]==after[k] for k in before)
