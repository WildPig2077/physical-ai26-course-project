"""Focused CPU checks for the bounded gate experiment. No simulator or weights needed."""
import hashlib

import numpy as np
import pytest

from scripts.diagnostics.house_righting import audit, gate_adjust as trim, gate_compare as compare, rollout

HOME = np.r_[0.,np.deg2rad(-34),0.,-3*np.pi/4,0.,np.pi/2,np.pi/4,.04,.04]


def test_seed_cli_and_archive_identity(tmp_path,monkeypatch):
    flags = ["--kind","vision","--model-dir","model","--pilot-seed","9321","--raise-mm","3"]
    for parser, extras in ((rollout.build_parser(),["--out-dir","new"]),
                           (audit.build_parser(),["run","--out","audit.csv"])):
        assert not parser.parse_args(flags+extras).gate_trim
        assert parser.parse_args(flags+extras+["--gate-trim"]).gate_trim
    assert rollout.case_specs([56],pilot_seed=9321)[56][0]["family_seed"]==657614609
    with pytest.raises(ValueError):
        rollout.case_specs([54],pilot_seed=9321)
    model = tmp_path/"model.npz"
    model.write_bytes(b"dummy")
    sha = hashlib.sha256(b"dummy").hexdigest()
    monkeypatch.setattr(audit.yaw,"FROZEN",{4:(sha,)})
    for filename in ("rollout.py","house_xy_yaw_rollout.py","gate_adjust.py"):
        (tmp_path/filename).write_bytes(b"public runner")
    def sources(weight,*,raise_mm,gate_trim):
        common = [tmp_path/"rollout.py", tmp_path/"house_xy_yaw_rollout.py", weight]
        return common + ([tmp_path/"gate_adjust.py"] if gate_trim else [])
    monkeypatch.setattr(rollout,"source_files",sources)
    for runner,(digest,seeds,adjusted) in audit.ARCHIVED.items():
        seed = seeds[-1]
        original = {runner:digest, "house_xy_yaw_rollout.py":audit.BASE_YAW, "model.npz":sha}
        if adjusted:
            original["gate_adjust.py"] = audit.TRIM_POLICY
        opts = dict(pilot_seed=seed,raise_mm=3,gate_trim=adjusted)
        assert audit.sources(original,model,**opts)
        for key in original:
            with pytest.raises(ValueError):
                audit.sources({**original,key:"0"*64},model,**opts)
        with pytest.raises(ValueError):
            audit.sources(original,model,**{**opts,"pilot_seed":9318 if seed==9321 else 9321})
        with pytest.raises(ValueError):
            audit.sources(original,model,**{**opts,"gate_trim":not adjusted})
    with pytest.raises(ValueError,match="no legacy"):
        audit.sources({},model,legacy=True,pilot_seed=9321)


def test_trim_window_clipping_and_clearance_veto():
    pose = dict(red_xy=[3.29,.845],red_yaw_deg=0.,green_xy=[3.45,.82],green_yaw_deg=0.)
    paths,meta = trim.up.path(HOME,**pose)
    assert meta["ok"]
    ref = paths["approach"][-1]
    q = np.r_[ref,.04,.04]
    q[[0,2]] += [-.005,.001]
    data = trim.pulse(q,ref,pose)
    cmd = np.r_[ref,1.].astype(np.float32)
    for i,gain in ((174,1.),(186,1.),(187,-.75),(191,-.75)):
        out = trim.adjust(cmd,data,i)
        np.testing.assert_allclose(out-cmd,gain*np.array([.0036,0.,-.0015,0.,0.,0.,0.,0.]),atol=2e-7)
    for i in (173,192):
        with pytest.raises(ValueError):
            trim.adjust(cmd,data,i)
    blocked = trim.pulse(q,ref,dict(pose,green_xy=[3.29,.88]))
    assert not blocked["safe"]
    np.testing.assert_array_equal(trim.adjust(cmd,blocked,174),cmd)


@pytest.mark.parametrize("wait",[0,4])
def test_reconstruct_wait_and_reject_an_extra_command(monkeypatch,wait):
    # Only a controller fixture. No simulator state is passed to the deployed pose estimator.
    spec = rollout.case_specs([56],pilot_seed=9318)[56]
    pose,paths,meta = rollout.prepare("known",HOME,None,None,spec,raise_mm=3)
    monkeypatch.setattr(audit,"estimate",lambda *_:pose)
    approach = paths["approach"]
    i = len(approach)+wait
    refs = np.vstack((approach,np.tile(approach[-1],(wait,1)),paths["push"],paths["exit"]))
    refs = np.vstack((refs,np.tile(refs[-1],(440-len(refs),1))))
    q = np.tile(HOME,(441,1))
    q[1:,:7] = refs
    q[171:i+1,:7] = approach[-1]
    if wait:
        q[171:175,[0,2]] -= .004
    v = np.zeros_like(q)
    m = trim.up.geometry(q,meta)
    ctl = audit.controller.Controller(HOME)
    cmds = np.array([ctl.update(ref,q[j],v[j]) for j,ref in enumerate(refs)])
    data = trim.pulse(q[174],approach[-1],pose) if wait else {}
    for j in range(174,i):
        cmds[j] = trim.adjust(cmds[j],data,j)
    row = dict(kind="vision",input=pose,plan=meta,gate_trim=data,push_started=True,alarms=[],
               gate=dict(step=i,last_four_mm=m[i-3:i+1],alarm=[],passed=True),rate_limited_steps=ctl.clips)
    t = dict(joint_pos=q,joint_vel=v,commands=cmds,nominal_arm=refs,
             measured_finger_mm=m,contacts=np.zeros((441,7)))
    args = (t,row,dict(state={},cameras={"front":{}}),None,None,np.zeros((441,11,17)))
    assert audit.check_prefix(*args,raise_mm=3,gate_trim=True)[1]
    with pytest.raises(ValueError,match="trim protocol"):
        audit.check_prefix(*args,raise_mm=3)
    row["plan"]["push_dir_xy"] = row["plan"]["ridge_dir_xy"]
    with pytest.raises(ValueError,match="push_dir_xy"):
        audit.check_prefix(*args,raise_mm=3,gate_trim=True)
    row["plan"]["push_dir_xy"] = (-np.array(row["plan"]["ridge_dir_xy"])).tolist()
    cmds[i,0] += .001
    with pytest.raises(ValueError,match="push/hold"):
        audit.check_prefix(*args,raise_mm=3,gate_trim=True)


def test_same_step_has_three_distinct_signals_and_observed_load():
    row = dict(plan=dict(active="left",push_dir_xy=[1.,0.]))
    k = np.arange(441)
    t = dict(joint_pos=np.tile(HOME,(441,1)),nominal_arm=np.tile(HOME[:7],(440,1)),
             commands=np.tile(np.r_[HOME[:7],1.],(440,1)),link_pos_m=np.zeros((441,11,3)),
             contacts=np.zeros((441,7)),red_center_m=np.zeros((441,3)),
             red_quat_wxyz=np.tile([1.,0.,0.,0.],(441,1)),measured_finger_mm=np.zeros((441,6)))
    t["link_pos_m"][:,8,0] = k*.001
    t["commands"][189,0] += .003
    t["red_center_m"][:,0] = np.maximum(0,k-210)*.0005
    t["contacts"][:,2] = 1.
    t["contacts"][210:213,3] = .2
    fields = dict(gate_step=190,pushed=1,first_touch=210,finger="left")
    ev = list(compare.events(row,t,fields,[174,190,192]))
    assert [x["step"] for x in ev]==[174,190,192,208,209,210,211,212]
    assert ev[1]["nominal_xy_mm_s"]==0 and ev[1]["target_xy_mm_s"]>0
    assert fields["gate_xy_mm_s"]==pytest.approx(60.)
    assert ev[-3]["loaded_advance_mm"] is None
    assert ev[-2]["loaded_advance_mm"]==pytest.approx(.5)
    assert ev[-2]["roof_forward_mm_s"]==pytest.approx(30.)


def test_pairing_never_fills_missing_outcomes():
    with pytest.raises(ValueError,match="pairs"):
        compare.compare({56:None},{56:None})
    with pytest.raises(ValueError,match="pairs"):
        compare.compare({56:None,57:None},{57:None,56:None},[56,57])
    empty = compare.summarize([])
    assert empty["delta_success_pp"] is None
    assert set(empty["common_success_median_delta"].values())=={None}
