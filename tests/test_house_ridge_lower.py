"""Regression tests for the optional ridge-lowering experiment after bridge search."""
import numpy as np
import pytest

from scripts.diagnostics.house_righting import grasp_dwell as gd


def harness(monkeypatch, *, success=None, fault=None, reverse=False):
    red = dict(xy_m=np.zeros(2), yaw_deg=0.)
    green = dict(xy_m=np.array([-.04 if reverse else .04, .06]), yaw_deg=90.)
    prior = (dict(red=red, green=green), None,
             dict(ok=False, violations=["approach_bridge_gap"], selected_yaw_deg=[0., 90.]),
             dict(narrow=False, open_gap_mm=-2.))
    grip = np.ones(775, np.float32)
    grip[215:640] = -1.
    model = {"grip": grip}
    checks, alternatives = [], []

    def propose(model, q, pick, place, gr, gg, *, ridge_drop_mm=0.):
        cmd = np.ones((775, 8), np.float32)
        cmd[:, 7] = model["grip"]
        meta = dict(ok=True, violations=[], selected_yaw_deg=[gr, gg])
        if ridge_drop_mm:
            assert len(checks) >= 64
            shift = (18.+ridge_drop_mm)*(1 if reverse else -1)
            np.testing.assert_allclose(pick, [shift*.001, 0.], rtol=0, atol=1e-10)
            np.testing.assert_allclose(place-green["xy_m"], [0., shift*.001], rtol=0, atol=1e-10)
            alternatives.append((shift, ridge_drop_mm))
            if fault == "IK":
                raise ValueError("unreachable")
            if fault == "singular":
                raise np.linalg.LinAlgError
            if fault == "no_plan":
                return None, meta
            if fault == "wrong_wrist":
                meta["selected_yaw_deg"] = [180., 270.]
            if fault == "rate":
                meta["violations"] = ["joint_target_rate"]
            if fault == "failed":
                meta["ok"] = False
            if fault == "changed_action":
                cmd[209, 7] = -1.
        return cmd, meta

    def sweep(q, trial, pose, gr):
        checks.append(trial)
        if success is not None and success > 64 and len(checks) == success+1:
            np.testing.assert_array_equal(np.argwhere(trial != checks[-2]), [[i, 7] for i in range(211, 215)])
            return (5.5, 5., 5.)
        if len(checks) > 64:
            np.testing.assert_array_equal(trial[:, 7], grip)
            if fault in ("bridge", "roof", "table", "missing", "infinite"):
                return {"bridge": (5.499, 6., 6.), "roof": (6., 4.999, 6.),
                        "table": (6., 6., 4.999), "missing": (6., np.nan, 8.),
                        "infinite": (np.inf, 8., 8.)}[fault]
        return (5.5, 5., 5.) if success == len(checks) else (4., 8., 9.)

    monkeypatch.setattr(gd, "_original", lambda *args: prior)
    monkeypatch.setattr(gd.base.planner, "plan", propose)
    monkeypatch.setattr(gd, "sweep", sweep)
    return prior, checks, alternatives, lambda refine=True: gd.plan(model, None, None, None, 0., refine=refine)


@pytest.mark.parametrize("index", [1, 16, 17, 57, 64])
def test_earlier_sweep_wins(monkeypatch, index):
    prior, checks, alternatives, run = harness(monkeypatch, success=index)
    pose, trial, _, info = run()
    assert len(checks) == index and not alternatives and "ridge_drop_mm" not in info
    assert pose is prior[0] and trial is checks[-1]


@pytest.mark.parametrize("count", [1, 2, 3])
@pytest.mark.parametrize("reverse", [True, False])
def test_extra_order_direction_and_first_pass(monkeypatch, count, reverse):
    _, checks, alternatives, run = harness(monkeypatch, success=64+count, reverse=reverse)
    _, trial, _, info = run()
    expected = [(d if reverse else -d, d-18.) for d in (18.5, 19., 19.5)][:count]
    assert len(checks) == 65+count and alternatives == expected
    assert (info["ridge_shift_mm"], info["ridge_drop_mm"]) == expected[-1]
    assert info["narrow"] and (info["begin"], info["dwell"], info["switches"]) == (211, 1, 2)
    assert (np.flatnonzero(np.diff(trial[:, 7]))+1).tolist() == [211, 640]


@pytest.mark.parametrize("fault", [None, "bridge", "roof", "table", "missing", "infinite", "failed",
                                    "IK", "singular", "no_plan", "rate", "wrong_wrist", "changed_action"])
def test_all_rejected_preserves_refusal(monkeypatch, fault):
    prior, _, alternatives, run = harness(monkeypatch, fault=fault)
    assert run() is prior
    assert alternatives == [(-18.5, .5), (-19., 1.), (-19.5, 1.5)]


@pytest.mark.parametrize("condition", ["disabled", "other", "mixed", "missing_red", "no_gap", "nonfinite"])
def test_unrelated_refusals_do_not_search(monkeypatch, condition):
    prior, checks, alternatives, run = harness(monkeypatch)
    if condition == "other":
        prior[2]["violations"] = ["joint_target_rate"]
    elif condition == "mixed":
        prior[2]["violations"].append("joint_target_rate")
    elif condition == "missing_red":
        prior[0]["red"] = None
    elif condition == "no_gap":
        del prior[3]["open_gap_mm"]
    elif condition == "nonfinite":
        prior[3]["open_gap_mm"] = np.nan
    assert run(condition != "disabled") is prior and not checks and not alternatives


@pytest.mark.parametrize("bad", [-.5, .25, 1.25, 1.75, 2., np.nan, np.inf, True, 1])
def test_unapproved_descent_rejected_before_ik(monkeypatch, bad):
    planner = gd.base.planner
    monkeypatch.setattr(planner.arm, "model_version", lambda _: 4)
    model = dict(grip=np.ones(775), events=np.array([215,640]))
    with pytest.raises(ValueError, match="Unknown ridge descent"):
        planner.plan(model, np.zeros(9), [0.,0.], [1.,0.], 0., 90., ridge_drop_mm=bad)


@pytest.mark.parametrize("drop", [0., .5, 1., 1.5, 2.5, 3., 3.5, 4.5, 5., 5.5])
def test_cartesian_height_envelope_preserves_anchors_and_weights(monkeypatch, drop):
    planner = gd.base.planner
    arm = planner.arm
    model = dict(grip=np.ones(775), events=np.array([215,640]), startup_end=107,
                 sigma=1, grasp_raise_m=np.array(.005), mean_p=np.zeros((775,3)),
                 mean_R=np.zeros((775,3,3)), reference=np.zeros((775,7)),
                 gains=np.zeros((775,2)), xy0=np.zeros((2,2)))
    snapshot = {k:np.copy(v) for k,v in model.items()}

    def decode(q, positions, rotations):
        out = q.copy()
        out[:, :3] = positions
        return out

    monkeypatch.setattr(arm, "forward", lambda q: (q[:, :3].copy(), None))
    monkeypatch.setattr(arm, "decode", decode)
    monkeypatch.setattr(arm, "_smooth_commands", lambda q, *_: q.copy())
    args = (model, np.zeros(9), np.zeros((2,2)))
    baseline = planner._reference(*args)
    trial = planner._reference(*args, ridge_drop_mm=drop)
    np.testing.assert_array_equal(trial[:, [0,1,3,4,5,6]], baseline[:, [0,1,3,4,5,6]])
    np.testing.assert_allclose(baseline[:,2]-trial[:,2], arm.height_offset(model)*drop/5., atol=1e-12)
    np.testing.assert_allclose(trial[[0,107,215,640,-1],2], [0,0,(5-drop)*.001,(5-drop)*.001,0], atol=1e-12)
    if drop == 0:
        np.testing.assert_array_equal(trial, baseline)
    for field in model:
        np.testing.assert_array_equal(model[field], snapshot[field])
