"""Timing-only experiment. Run only with the separate preclose controller."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting import grasp_dwell as gd


def experiment(monkeypatch, *, original_ok=0, select=1, retry=(5.5,5.,5.)):
    pose = dict(red=dict(xy_m=np.zeros(2), yaw_deg=0.), green=dict(xy_m=np.array([.04,.06]),yaw_deg=90.))
    baseline = (pose, None, dict(ok=False,violations=["approach_bridge_gap"],selected_yaw_deg=[0.,90.]),
                dict(narrow=False,open_gap_mm=-2.))
    grip = np.ones(775,np.float32)
    grip[215:640] = -1.
    model = {"grip":grip.copy()}
    snapshots = []
    shifts = []
    def planner(model,q,red,green,a,b,*,ridge_drop_mm=0.):
        if ridge_drop_mm:
            shifts.append((round(red[0]*1000,3),ridge_drop_mm))
        cmd = np.arange(775*8,dtype=np.float32).reshape(775,8)*1e-6
        cmd[:,7] = grip
        return cmd,dict(ok=True,violations=[],selected_yaw_deg=[a,b])
    def sweep(q,command,p,g):
        snapshots.append(command.copy())
        if len(snapshots) == original_ok or len(snapshots) == 64+select:
            return 5.5, 5., 5.
        if len(snapshots)==65+select:
            return retry
        return 5.49, 8., 8.
    monkeypatch.setattr(gd,"_original",lambda *args:baseline)
    monkeypatch.setattr(gd.base.planner,"plan",planner)
    monkeypatch.setattr(gd,"sweep",sweep)
    result=gd.plan(model,None,None,None,None,refine=True)
    np.testing.assert_array_equal(model["grip"],grip)
    return baseline,result,snapshots,shifts


@pytest.mark.parametrize("select",[1,2,3])
def test_one_timing_change(monkeypatch,select):
    baseline,result,seen,shifts=experiment(monkeypatch,select=select)
    assert len(seen)==65+select
    assert shifts==[(-18.5,.5),(-19.,1.),(-19.5,1.5)][:select]
    assert result is not baseline
    np.testing.assert_array_equal(np.argwhere(seen[-1]!=seen[-2]),[[i,7] for i in range(211,215)])
    np.testing.assert_array_equal(result[1],seen[-1])
    assert np.flatnonzero(np.diff(result[1][:,7])).tolist()==[210,639]
    assert result[3]["begin"]==211 and result[3]["preclose_ticks"]==4 and result[3]["switches"]==2


@pytest.mark.parametrize("retry",[(5.499,6.,6.),(6.,4.999,6.),(6.,6.,4.999),
                                   (np.inf,8.,8.),(6.,np.nan,8.),(8.,8.,np.nan)])
def test_failed_timing_rejected_without_longer_offset(monkeypatch,retry):
    baseline,result,seen,shifts=experiment(monkeypatch,retry=retry)
    assert result is baseline and len(seen)==66 and shifts==[(-18.5,.5)]


@pytest.mark.parametrize("i",[1,57,64])
def test_previous_candidates_unchanged(monkeypatch,i):
    _,result,seen,shifts=experiment(monkeypatch,original_ok=i)
    assert len(seen)==i and shifts==[]
    np.testing.assert_array_equal(result[1],seen[-1])
    assert "preclose_ticks" not in result[3]
