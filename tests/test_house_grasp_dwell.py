"""No simulator, weights, or recorded pilot traces are needed."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting import grasp_dwell as dwell


def test_slide_requires_fresh_reference():
    row = {"input":{"red_yaw_deg":40.}}
    assert dwell.reference(row) == 40.
    row["reposition"] = dict(started=True, estimate=dict(ok=True, reason="side", red_yaw_deg=44.))
    assert dwell.reference(row) == 44.
    row["reposition"]["estimate"]["ok"] = False
    with pytest.raises(ValueError):
        dwell.reference(row)


@pytest.mark.parametrize("gaps,switches", [([5.],16), ([4.,6.],18), ([4.,4.,6.],30), ([4.,4.,4.],38)])
def test_change_jaws_only_if_clearance_survives(monkeypatch,gaps,switches):
    cmd = np.zeros((775,8),np.float32)
    cmd[:,7] = 1.
    cmd[175:640,7] = -1.
    cmd[179:215:2,7] = 1.
    pose, meta = {"green":{}}, {"selected_yaw_deg":[0.,0.]}
    monkeypatch.setattr(dwell.base,"plan",lambda *a:(pose,cmd,meta,dict(narrow=True)))
    checks = iter(gaps)
    monkeypatch.setattr(dwell,"gap",lambda *a:next(checks))
    _,out,_,info = dwell.plan(None,None,None,None,0.)
    assert np.array_equal(out[:,:7],cmd[:,:7]) and np.array_equal(out[215:],cmd[215:])
    assert np.isin(out[:,7],[-1.,1.]).all()
    assert np.count_nonzero(np.diff(out[:,7])) == info["switches"] == switches


def test_no_extra_closing_depth():
    cmd = np.ones((775,8),np.float32)
    cmd[210:215,7] = -1.
    with pytest.raises(ValueError,match="closing depth"):
        dwell.gap(cmd,{},0.)
