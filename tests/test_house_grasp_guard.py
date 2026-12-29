"""CPU checks for the binary pre-grasp and the collision-envelope test."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting import grasp_guard as guard


def test_lip_is_clipped_at_inflated_bridge_top(monkeypatch):
    # Upper vertex overhangs the bridge. The segment cuts the inflated top at
    # x=45 mm. Ignoring that edge would give a spurious 5 mm extra clearance.
    top = guard.push.p.TABLE + .038554 + guard.PAD
    part = np.tile([[[.05,0.,top-.001],[0.,0.,top+.009]]],(215,1,1))
    monkeypatch.setattr(guard.push, "_hulls", lambda q:(None, (part,)))
    green = dict(xy_m=[0.,0.], yaw_deg=0.)
    assert guard.margin(np.zeros((775,8)), green, 0, False) == pytest.approx(45 - 32.129)


def run(monkeypatch, *, free=False, excluded=10, accept=True):
    changes = []
    def image(_, calibration, *, visible):
        return dict(red=dict(xy_m=[0.,0.],yaw_deg=0. if visible else 123.,
                             excluded_interface=excluded),green=dict(xy_m=[-.08,.08],yaw_deg=90.))
    base = np.zeros((775,8), np.float32)
    base[:,7] = 1.
    base[215:640,7] = -1.
    def commands(model,q0,red,green,a,b):
        changes.append((red,green))
        return base.copy(), dict(ok=True,violations=[],selected_yaw_deg=[a,b])
    def gap(cmd,green,yaw,narrow):
        return 7. if free or (accept and narrow and len(changes)>1) else -1.
    monkeypatch.setattr(guard.yaw, "from_image", image)
    monkeypatch.setattr(guard.planner, "plan", commands)
    monkeypatch.setattr(guard, "margin", gap)
    return base, changes, guard.plan(None,np.zeros(9),None,None,0.)


def test_narrow_only_when_needed_and_preserve_transport_offset(monkeypatch):
    base,changes,(pose,cmd,meta,info) = run(monkeypatch)
    assert info["contour"] and pose["red"]["yaw_deg"] == 0.
    assert meta["ok"] and info["narrow"] and info["ridge_shift_mm"] == 4
    np.testing.assert_allclose(changes[-1][0],[.004,0.])
    np.testing.assert_allclose(changes[-1][1],[-.08,.084])
    assert np.array_equal(cmd[:175],base[:175]) and np.array_equal(cmd[215:],base[215:])
    assert (cmd[175:179,7] == -1.).all()
    np.testing.assert_array_equal(cmd[179:215,7], np.tile([1.,-1.],18))


def test_safe_approach_and_no_occlusion_keep_original(monkeypatch):
    base,changes,(pose,cmd,_,info) = run(monkeypatch,free=True,excluded=0)
    assert not info["contour"] and pose["red"]["yaw_deg"] == 123.
    assert len(changes) == 1 and np.array_equal(cmd,base) and not info["narrow"]


def test_no_nominal_clearance_no_execution(monkeypatch):
    _,_,(_,cmd,meta,info) = run(monkeypatch,accept=False)
    assert cmd is None and not meta["ok"]
    assert meta["violations"] == ["approach_bridge_gap"] and not info["narrow"]
