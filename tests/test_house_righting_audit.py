"""CPU-only guards for the fallen-roof audit. No weights or simulator needed."""
import hashlib

import numpy as np
import pytest

from scripts.diagnostics.house_righting import audit, rollout

K = audit.K


def trace():
    off = np.zeros(K+1)
    contacts = np.zeros((K+1,7))
    contacts[:,1:3] = 1
    return dict(contacts=contacts, roof_bridge_norm_N=off.copy(), red_tilt_deg=off.copy(),
                green_tilt_deg=off.copy(), red_speed_m_s=off.copy(), green_speed_m_s=off.copy())


def test_recovery_excludes_zero_and_is_distinct_from_final_window():
    sample = trace()
    sample["red_tilt_deg"][30] = 90
    sample["red_speed_m_s"][K] = .015  # strict <15 mm/s
    row = dict(righting=rollout.righted(sample))
    assert audit.righted(row,sample)==60
    assert not row["righting"]["passed"]
    row["righting"]["passed"] = True
    with pytest.raises(ValueError,match="righting outcome"):
        audit.righted(row,sample)


@pytest.mark.parametrize("column",range(6))
def test_one_missing_load_or_one_unwanted_contact_breaks_terminal_hold(column):
    sample = trace()
    sample["contacts"][K-29,column] = 0 if column in (1,2) else .1
    row = dict(righting=rollout.righted(sample))
    assert audit.righted(row,sample)==30
    assert not row["righting"]["passed"]


def test_lateral_roof_contact_cannot_hide_behind_zero_vertical_force():
    sample = trace()
    sample["roof_bridge_norm_N"][1:] = .05
    row = dict(righting=rollout.righted(sample))
    assert audit.righted(row,sample) is None
    assert not row["righting"]["passed"]


def test_first_success_and_only_valid_stopping_points():
    audit.check_stop(1178,True,np.array([1178]))
    for n in (K,1200):
        audit.check_stop(n,False,[])
    for args in ((1179,True,[1178,1179]),(1200,True,[]),(1200,False,[1199]),(1199,False,[])):
        with pytest.raises(ValueError,match="first sustained"):
            audit.check_stop(*args)


def test_geometry_rejection_is_a_full_hold_and_cannot_claim_a_push():
    q0 = np.array([0,np.deg2rad(-34),0,-3*np.pi/4,0,np.pi/2,np.pi/4,.04,.04])
    pose,_,meta = rollout.prepare("known",q0,None,None,audit.SPEC[58])
    assert not meta["ok"] and "roof_bridge" in meta["violations"]
    home = np.float32([*q0[:7],1.])
    scene = {"state":{"warmup_action":home}}
    row = dict(kind="known",input=pose,plan=meta,gate={},alarms=[],push_started=False)
    q = np.tile(q0,(K+1,1))
    t = dict(joint_pos=q,joint_vel=np.zeros_like(q),measured_finger_mm=audit.push.geometry(q,meta),
             commands=np.tile(home,(K,1)),nominal_arm=np.tile(home[:7],(K,1)),contacts=np.zeros((K+1,7)))
    force = np.zeros((K+1,11,17))
    _,issued = audit.check_prefix(t,row,scene,pose,None,force)
    assert not issued
    t["commands"][190,0] += .001
    with pytest.raises(ValueError,match="push/hold"):
        audit.check_prefix(t,row,scene,pose,None,force)


def test_fk_does_not_trust_saved_link_positions():
    q = np.tile([0,np.deg2rad(-34),0,-3*np.pi/4,0,np.pi/2,np.pi/4,.04,.04],(2,1))
    raw = dict(joint_pos=q,link_pos_m=np.zeros((2,11,3)),link_quat_wxyz=np.tile([1.,0.,0.,0.],(2,11,1)))
    with pytest.raises(ValueError,match="FK"):
        audit.check_measures(raw)


def test_no_ground_truth_switch_when_fresh_image_says_side(monkeypatch):
    monkeypatch.setattr(audit,"estimate",lambda *_: {"reason":"side","ok":True})
    row = dict(new_cameras={"front":{}},after={"reason":"side","ok":True},
               righting={"passed":True},alarms=[],planned_followup=True)
    with pytest.raises(ValueError,match="handoff decision"):
        audit.handoff(row,{},None,None,{"ok":True},True)


def test_reject_missing_repeated_and_out_of_range_indices():
    assert audit.select([56,57],[57])==[57]
    for ids,selected in (([56,56],None),([56],[57]),([56],[56,56]),([80],None),([],None)):
        with pytest.raises(ValueError):
            audit.select(ids,selected)


def test_legacy_manifest_does_not_allow_mixing_pilots(tmp_path,monkeypatch):
    weight = tmp_path/"model.npz"
    weight.write_bytes(b"dummy")
    sha = hashlib.sha256(b"dummy").hexdigest()
    monkeypatch.setattr(audit.yaw,"FROZEN",{4:(sha,)})
    monkeypatch.setitem(audit.LEGACY,"model.npz",sha)
    low = audit.LEGACY.copy()
    high = low.copy()
    high.pop("run_e.py")
    high.update(audit.LEGACY_RAISED)
    for raised,record in ((False,low),(True,high)):
        audit.sources(record,weight,raised,True)
        with pytest.raises(ValueError,match="manifest"):
            audit.sources(record,weight,not raised,True)
        with pytest.raises(ValueError,match="manifest"):
            audit.sources(dict(record,**{"upright_push.py":"x"}),weight,raised,True)
    for mm in (2, 3, 4):
        record = {k:v for k,v in low.items() if k != "run_e.py"}
        record.update(audit.LEGACY_HEIGHTS[mm])
        audit.sources(record,weight,legacy=True,raise_mm=mm)
        with pytest.raises(ValueError,match="manifest"):
            audit.sources(record,weight,legacy=True,raise_mm=3 if mm==4 else 4)


def test_height_cli_and_manifest():
    for parser, request in (
        (rollout.build_parser(), ["--out-dir", "trial"]),
        (audit.build_parser(), ["trial", "--out", "checked.csv"]),
    ):
        args = [*request, "--kind", "vision", "--model-dir", "v4"]
        for flags, expected in (([], 0), (["--raise-push"], 2), (["--raise-mm", "4"], 4)):
            opt = parser.parse_args([*args, *flags])
            assert rollout.height_mm(opt.raise_push, opt.raise_mm) == expected
        for flags in (["--raise-push", "--raise-mm", "0"], ["--raise-mm", "1"]):
            with pytest.raises(SystemExit):
                parser.parse_args([*args, *flags])
    audit.check_height(dict(raise_push=True,raise_mm=4),4)
    for bad in (3, 4., None):
        with pytest.raises(ValueError,match="height"):
            audit.check_height(dict(raise_push=True,raise_mm=bad),4)


def test_reject_mislabeled_or_altered_push():
    q0 = np.array([0,np.deg2rad(-34),0,-3*np.pi/4,0,np.pi/2,np.pi/4,.04,.04])
    pose,paths,plan = rollout.prepare("known",q0,None,None,audit.SPEC[56],raise_mm=4)
    refs = np.vstack((paths["approach"],paths["push"],paths["exit"]))
    refs = np.vstack((refs,np.tile(refs[-1],(K-len(refs),1))))
    q = np.tile(q0,(K+1,1))
    q[1:,:7] = refs
    q[171:175,:7] = paths["approach"][-1]
    v = np.zeros_like(q)
    m = audit.push.geometry(q,plan)
    ctl = audit.controller.Controller(q0)
    cmds = np.array([ctl.update(ref,q[j],v[j]) for j,ref in enumerate(refs)])
    trace = dict(joint_pos=q,joint_vel=v,commands=cmds,nominal_arm=refs,
                 measured_finger_mm=m,contacts=np.zeros((K+1,7)))
    gate = dict(step=174,last_four_mm=m[171:175],alarm=[],passed=True)
    row = dict(kind="known",input=pose,plan=plan,gate=gate,alarms=[],
               push_started=True,rate_limited_steps=ctl.clips)
    args = (trace,row,{"state":{}},pose,None,np.zeros((K+1,11,17)))
    assert audit.check_prefix(*args,raise_mm=4)[1]
    with pytest.raises(ValueError,match="height"):
        audit.check_prefix(*args,raise_mm=3)
    cmds[210,2] += .001
    with pytest.raises(ValueError,match="push/hold"):
        audit.check_prefix(*args,raise_mm=4)
