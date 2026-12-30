"""CPU-only control and archive checks. No artificial contact or success labels."""
import hashlib
import json

import numpy as np
import pytest

from scripts.diagnostics.house_righting import audit, early_lift as lift, ridge_reseat, ridge_track, rollout

HOME = np.r_[0., np.deg2rad(-34), 0., -3*np.pi/4, 0., np.pi/2, np.pi/4, .04, .04]
POSE = dict(red_xy=[3.29, .845], red_yaw_deg=0., roll_deg=-90.,
            green_xy=[3.45, .82], green_yaw_deg=0.)
CAMERA = dict(pos_m=None, quat_wxyz=None, intrinsics=None)


def fixture(monkeypatch, gate=174):
    paths, plan = lift.side_plan.path(HOME, **POSE)
    assert plan["ok"]
    offset = lift.STEP-gate
    q = np.r_[paths["push"][offset-1], .04, .04]
    # Simulate a clear contour displaced with the active pad. Real FK/IK
    # and collision geometry run normally, only the contour fit is stubbed.
    slide = -lift.side_plan.geometry(q, plan)[0, 5] - 10.
    obs = dict(observed=True, mean_edge_error_px=.2, high_deg=5., low_deg=0., turn_deg=0.,
               yaw_change_deg=0., xy_mm=[3290., 845.-slide])
    monkeypatch.setattr(lift.roof_observer, "estimate_turn", lambda *a, **kw:obs)
    return paths, plan, q, obs, offset


@pytest.mark.parametrize("gate", [174, 180, 192])
def test_lift_preserves_prior_references_xy_attitude_and_rejoins(monkeypatch, gate):
    paths, plan, q, _, offset = fixture(monkeypatch, gate)
    original = np.vstack((paths["push"], paths["exit"]))
    stroke, leave, event = lift.choose(paths["push"], paths["exit"], offset, q, plan, POSE, None, CAMERA)
    assert event["applied"] and 0 < event["lift_mm"] <= 2
    assert event["floor_mm"] >= 24. and event["max_rate_ratio"] <= 1.
    assert min(event[k] for k in ("tool_bridge_mm", "nominal_roof_gap_mm", "passive_nominal_mm")) >= 5.
    np.testing.assert_array_equal(np.vstack((paths["push"], paths["exit"])), original)
    updated = np.vstack((stroke, leave))
    np.testing.assert_array_equal(updated[:offset], original[:offset])
    np.testing.assert_array_equal(updated[72+29:], original[72+29:])
    assert np.all(abs(np.diff(updated, axis=0))*60 <= lift.p.LIMIT)
    xyz, rotation = lift.p.arm.forward(original)
    pos, new_rotation = lift.p.arm.forward(updated)
    np.testing.assert_allclose(pos[:, :2], xyz[:, :2], atol=1e-6, rtol=0)
    np.testing.assert_allclose(new_rotation, rotation, atol=1e-5, rtol=0)
    delta = (pos[:, 2]-xyz[:, 2])*1000
    assert delta.min() >= -.001 and delta.max() == pytest.approx(event["lift_mm"], abs=.001)


@pytest.mark.parametrize("change,reason", [
    ({"observed":False}, "uncertain"),
    ({"mean_edge_error_px":1.51}, "uncertain"),
    ({"low_deg":0., "high_deg":20.}, "uncertain"),
    ({"low_deg":15., "high_deg":20.}, "normal"),
    ({"xy_mm":[3290., 840.]}, "within_slide"),
    ({"xy_mm":[3290., 805.]}, "distant"),
])
def test_uncertain_or_unneeded_lifts_change_nothing(monkeypatch, change, reason):
    paths, plan, q, obs, offset = fixture(monkeypatch)
    obs.update(change)
    stroke, leave, event = lift.choose(paths["push"], paths["exit"], offset, q, plan, POSE, None, CAMERA)
    assert not event["applied"] and event["reason"] == reason
    assert stroke is paths["push"] and leave is paths["exit"]


@pytest.mark.parametrize("veto", ["fingers", "tip_high", "tip_low", "bridge", "ik", "rate"])
def test_veto_keeps_both_sections(monkeypatch, veto):
    paths, plan, q, _, offset = fixture(monkeypatch)
    initial = POSE.copy()
    if veto == "fingers":
        q[7] -= .002
    elif veto.startswith("tip"):
        z = 35.390 if veto == "tip_high" else 23.9
        monkeypatch.setattr(lift.side_plan, "geometry", lambda *a:np.array([[z]]))
    elif veto == "bridge":
        initial.update(green_xy=[3.29, .82])
    elif veto == "ik":
        def fail(*args):
            raise np.linalg.LinAlgError("singular")
        monkeypatch.setattr(lift.side_plan, "_solve", fail)
    elif veto == "rate":
        monkeypatch.setattr(lift.p, "LIMIT", np.full(7, 1e-5))
    stroke, leave, event = lift.choose(paths["push"], paths["exit"], offset, q, plan, initial, None, CAMERA)
    assert not event["applied"] and stroke is paths["push"] and leave is paths["exit"]


@pytest.mark.parametrize("reseat,tracking", [(False,False), (True,False), (True,True)])
def test_reconstruct_feedback_and_reject_changed_decision_or_reference(monkeypatch, reseat, tracking):
    paths, plan, _, obs, offset = fixture(monkeypatch)
    stroke, leave = paths["push"], paths["exit"]
    a = paths["approach"]
    q = np.tile(HOME, (441, 1))
    q[1:421, :7] = np.vstack((a, stroke, leave))
    q[171:175, :7] = a[-1]
    q[421:] = q[420]
    v = np.zeros_like(q)
    if tracking:
        obs["xy_mm"][0] += 9.5
    method = ridge_track if tracking else ridge_reseat if reseat else lift
    stroke, leave, event = method.choose(stroke, leave, offset, q[236], plan, POSE, None, CAMERA)
    assert event["applied"]
    refs = np.vstack((a, stroke, leave, np.tile(leave[-1], (20, 1))))
    ctl = audit.controller.Controller(HOME)
    commands = np.asarray([ctl.update(ref, q[j], v[j]) for j, ref in enumerate(refs)])
    if tracking:
        assert event["tracking"]["enabled"]
        for j in range(ridge_track.START,ridge_track.END):
            commands[j] = ridge_track.adjust(commands[j], refs[j-1], refs[j], q[j], v[j], j, event)
    m = lift.side_plan.geometry(q, plan)
    pose = dict(POSE, ok=True, reason="side")
    monkeypatch.setattr(audit, "estimate", lambda *a:pose)
    row = dict(kind="vision", input=pose, plan=plan, gate_trim={}, push_started=True, alarms=[],
               recovery=True, early_lift=event, rate_limited_steps=ctl.clips,
               gate=dict(step=174, last_four_mm=m[171:175], alarm=[], passed=True))
    t = dict(joint_pos=q, joint_vel=v, commands=commands, nominal_arm=refs,
             measured_finger_mm=m, contacts=np.zeros((441, 7)))
    args = (t, row, dict(state={}, cameras={"front":CAMERA}), None, None, np.zeros((441, 11, 17)))
    flags = dict(raise_mm=3, gate_trim=True, recovery=True, lift_rgb=np.zeros((480,640,3), dtype=np.uint8))
    if reseat:
        flags["ridge_reseat"] = True
        with pytest.raises(ValueError, match="reseat flag"):
            audit.check_prefix(*args, **flags)
        row["ridge_reseat"] = True
    if tracking:
        flags["ridge_track"] = True
        with pytest.raises(ValueError, match="tracking flag"):
            audit.check_prefix(*args, **flags)
        row["ridge_track"] = True
    assert audit.check_prefix(*args, **flags)[1]
    with pytest.raises(ValueError, match="reseat flag|early lift flag"):
        audit.check_prefix(*args, **dict(flags, lift_rgb=None))
    row["early_lift"] = dict(event, applied=False)
    with pytest.raises(ValueError, match="early lift decision"):
        audit.check_prefix(*args, **flags)
    row["early_lift"] = event
    refs[236, 0] += .001
    with pytest.raises(ValueError, match="reference trajectory"):
        audit.check_prefix(*args, **flags)


def test_flags_require_an_explicit_matching_opt_in(tmp_path):
    flags = ["--kind","vision","--model-dir","model","--raise-mm","3","--gate-trim","--recovery","--refined-handoff"]
    for parser, args in ((rollout.build_parser(), ["--out-dir","new"]),
                         (audit.build_parser(), ["run","--out","report.csv"])):
        assert not parser.parse_args(flags+args).early_lift
        assert parser.parse_args(flags+args+["--early-lift"]).early_lift
        assert not parser.parse_args(flags+args+["--early-lift"]).ridge_reseat
        assert parser.parse_args(flags+args+["--early-lift","--ridge-reseat"]).ridge_reseat
        assert not parser.parse_args(flags+args+["--early-lift","--ridge-reseat"]).ridge_track
        assert parser.parse_args(flags+args+["--early-lift","--ridge-reseat","--ridge-track"]).ridge_track
    weight = tmp_path/"model.npz"
    weight.write_bytes(b"synthetic")
    pin = hashlib.sha256(weight.read_bytes()).hexdigest()
    trial = dict(seed=9322,kind="vision",dt_s=1/60,camera_hz=30,prefix=440,cap=1200,window=[411,440],
                 task=rollout.paired.TASK,warmup_steps=5,raise_push=True,raise_mm=3,expected_model_sha256=pin)
    (tmp_path/"trial.json").write_text(json.dumps(trial))
    with pytest.raises(ValueError, match="trial early lift flag"):
        audit.batch(tmp_path, "vision", weight, raise_mm=3, pilot_seed=9322, gate_trim=True,
                    recovery=True, refined_handoff=True, early_lift=True, model_sha256=pin)
    with pytest.raises(ValueError, match="invalid early lift protocol"):
        audit.sources({},weight,raise_mm=3,gate_trim=True,recovery=True,early_lift=True,model_sha256=pin)
    opts = dict(raise_mm=3,gate_trim=True,recovery=True)
    before = {p.name for p in rollout.source_files(weight,**opts)}
    after = {p.name for p in rollout.source_files(weight,early_lift=True,**opts)}
    assert after-before == {"early_lift.py","roof_observer.py"}
    with pytest.raises(ValueError, match="archived runner"):
        audit.sources({"rollout.py":audit.PRE_LIFT_RUNNERS[0]},weight,**opts,
                      refined_handoff=True, early_lift=True, model_sha256=pin)
    assert {p.name for p in rollout.source_files(weight, **opts, early_lift=True, ridge_reseat=True)} - after == {"ridge_reseat.py"}
    with pytest.raises(ValueError, match="ridge reseat protocol"):
        audit.sources({},weight,**opts,refined_handoff=True, ridge_reseat=True, model_sha256=pin)
    with pytest.raises(ValueError, match="archived runner"):
        audit.sources({"rollout.py":audit.V1_LIFT_RUNNER},weight,**opts,
                      refined_handoff=True, early_lift=True, ridge_reseat=True, model_sha256=pin)
    with pytest.raises(ValueError, match="ridge tracking protocol"):
        audit.sources({},weight,**opts,refined_handoff=True, early_lift=True, ridge_track=True, model_sha256=pin)
    with pytest.raises(ValueError, match="archived runner"):
        audit.sources({"rollout.py":audit.V2_RESEAT_RUNNER},weight,**opts,
                      refined_handoff=True,early_lift=True,ridge_reseat=True,ridge_track=True,model_sha256=pin)


@pytest.mark.parametrize("gate", [174, 180, 192])
def test_reseat_centres_pad_repeats_original_travel_and_returns_home(monkeypatch, gate):
    paths, plan, q, obs, offset = fixture(monkeypatch, gate)
    stroke, leave, event = ridge_reseat.choose(paths["push"], paths["exit"], offset, q, plan, POSE, None, CAMERA)
    assert event["applied"] and event["reason"] == "ridge_reseat"
    assert event["max_rate_ratio"] <= 1. and event["floor_mm"] >= 24.
    assert min(event[k] for k in ("tool_bridge_mm", "nominal_roof_gap_mm", "passive_nominal_mm")) >= 5.
    assert stroke.shape == (72, 7) and leave.shape == (174, 7)
    np.testing.assert_array_equal(stroke[:offset], paths["push"][:offset])
    # Quintic interpolation and the launcher's 2:1 shaper have roundoff.
    np.testing.assert_allclose(leave[-1], paths["exit"][-1], rtol=0, atol=2e-15)
    chain = np.vstack((stroke, leave))
    assert (np.abs(np.diff(chain, axis=0))*60 <= lift.p.LIMIT).all()
    pad_steps = [offset + ridge_reseat.ALIGN - 1, offset + ridge_reseat.ALIGN + ridge_reseat.PRESS - 1]
    palm, _ = lift.push._hulls(np.column_stack((chain[pad_steps], np.full((2, 2), lift.p.OPEN))))
    ridge = np.asarray(obs["xy_mm"]) + [0, lift.HEIGHT_MM/2]
    np.testing.assert_allclose(palm[0, :2]*1000 + [0, 40], ridge + [0, 2], atol=.001, rtol=0)
    np.testing.assert_allclose((palm[1]-palm[0])*1000, [0, -31., 2.], atol=.001, rtol=0)


@pytest.mark.parametrize("case, reason", [
    ("uncertain","uncertain"), ("turn","already_turning"), ("tilt","unsupported_attitude"),
    ("drift","reseat_rejected"), ("rate","reseat_rejected"), ("singular","reseat_rejected"),
])
def test_reseat_veto_returns_unmodified_baseline_even_if_lift_was_plausible(monkeypatch, case, reason):
    paths, plan, q, obs, offset = fixture(monkeypatch)
    pose = POSE.copy()
    if case == "uncertain":
        obs.update(observed=False)
    elif case == "turn":
        obs.update(low_deg=5., turn_deg=5., high_deg=10.)
    elif case == "tilt":
        plan.update(tilt_deg=12.)
    elif case == "drift":
        # Far along the stroke but not separated across the corridor.
        pose.update(green_xy=[3.29, .6])
    elif case == "rate":
        # Only constrain the new stroke, not the pre-existing lift screen.
        old = ridge_reseat._check
        def veto(*args):
            monkeypatch.setattr(lift.p, "LIMIT", np.full(7,.0001))
            return old(*args)
        monkeypatch.setattr(ridge_reseat, "_check", veto)
    elif case == "singular":
        def fail(*args):
            raise np.linalg.LinAlgError("singular")
        monkeypatch.setattr(ridge_reseat, "_reference", fail)
    stroke, leave, event = ridge_reseat.choose(paths["push"], paths["exit"], offset, q, plan, pose, None, CAMERA)
    assert not event["applied"] and event["reason"] == reason
    assert stroke is paths["push"] and leave is paths["exit"]


@pytest.mark.parametrize("dx, enabled", [(0.,False), (9.5,True)])
def test_tracking_only_for_off_pad_preserves_both_nominal_paths(monkeypatch, dx, enabled):
    paths, plan, q, obs, offset = fixture(monkeypatch)
    obs["xy_mm"][0] += dx
    args = (paths["push"], paths["exit"], offset, q, plan, POSE, None, CAMERA)
    a, b, old = ridge_reseat.choose(*args)
    c, d, event = ridge_track.choose(*args)
    assert old["applied"] and event["tracking"]["enabled"] is enabled
    assert (event["tracking"]["outside_mm"] > 0.) == enabled
    np.testing.assert_array_equal(a,c)
    np.testing.assert_array_equal(b,d)
    if enabled:
        for check in event["tracking"]["bounds"].values():
            assert check["floor_mm"] >= 24.
            assert min(check[k] for k in ("tool_bridge_mm","nominal_roof_gap_mm","passive_nominal_mm")) >= 5.


@pytest.mark.parametrize("current,active", [(235,False), (236,True), (309,True), (310,False)])
def test_tracking_window_and_bound(current, active):
    event = dict(tracking=dict(enabled=True))
    ref = HOME[:7]
    cmd = np.r_[ref, 1.].astype(np.float32)
    for velocity in (-1.,1.):
        measured = np.full(9,velocity)
        out = ridge_track.adjust(cmd, ref, ref, HOME, measured, current, event)
        delta = out-cmd
        if active:
            np.testing.assert_allclose(delta[[0,2]], -velocity*ridge_track.MAX_RAD, rtol=0, atol=1e-7)
            assert not delta[[1,3,4,5,6,7]].any()
        else:
            assert out is cmd
        assert ridge_track.adjust(cmd,ref,ref,HOME,measured,current,{}) is cmd


def test_lift_and_pixel_margin_options_can_coexist():
    flags = ["--kind","vision","--model-dir","model","--raise-mm","3","--gate-trim",
             "--recovery","--refined-handoff","--pixel-margin","--retry-ridge",
             "--early-lift","--ridge-reseat","--ridge-track"]
    for parser, args in ((rollout.build_parser(), ["--out-dir","new"]),
                         (audit.build_parser(), ["run","--out","report.csv"])):
        opt = parser.parse_args(flags+args)
        assert opt.pixel_margin and opt.retry_ridge and opt.early_lift and opt.ridge_reseat and opt.ridge_track


@pytest.mark.parametrize("flag", ["early_lift","ridge_reseat","ridge_track"])
@pytest.mark.parametrize("replacement", [None, False, 0, 1])
def test_reject_unrecorded_or_untyped_flags(flag, replacement):
    record = dict(early_lift=True, ridge_reseat=True, ridge_track=True)
    if replacement is None:
        record.pop(flag)
    else:
        record[flag] = replacement
    with pytest.raises(ValueError, match=flag.replace("_"," ")+" flag"):
        audit._check_lift(record, "summary", True, True, True)
    with pytest.raises(ValueError, match="flag"):
        audit._check_lift(record, "summary", False, False, False)


def test_reposition_must_skip_tracking_and_preserve_pixel_margin(monkeypatch, tmp_path):
    # The two-stage route uses its own next image. It may never claim a
    # single-push intervention even when all options were enabled.
    from PIL import Image
    image = np.zeros((480,640,3), dtype=np.uint8)
    Image.fromarray(image).save(tmp_path/"step0236-front.png")
    np.savez(tmp_path/"trace.npz", joint_pos=np.zeros((441,9)))
    (tmp_path/"reset.json").write_text("{}")
    flags = dict(raise_mm=3, gate_trim=True, recovery=True, refined_handoff=True, pixel_margin=True,
                 early_lift=True, ridge_reseat=True, ridge_track=True)
    row = dict(flags, raise_push=True, early_lift=lift.skipped(), retry_ridge=False,
               ridge_extra_drop_mm=0., trace_sha256=rollout.digest(tmp_path/"trace.npz"),
               reset_sha256=rollout.digest(tmp_path/"reset.json"),
               frame_sha256={"step0236-front":audit.sha(image)},support={"bilateral_steps":0},
               reposition={"first":{"pixel_margin":{"rho_mm":2., "remaining_margin_mm":4.}}})
    monkeypatch.setattr(audit,"start",lambda *a,**k:None)
    monkeypatch.setattr(audit,"frames",lambda *a:{0:image,440:image})
    monkeypatch.setattr(audit,"check_samples",lambda *a:(None,None))
    monkeypatch.setattr(audit.audit_reposition,"verify",lambda *a:({},False))
    monkeypatch.setattr(audit,"check_prefix",lambda *a,**k:pytest.fail("overlapping controllers"))
    monkeypatch.setattr(audit,"handoff",lambda *a,**k:None)
    monkeypatch.setattr(audit,"outcome",lambda *a:dict(finger=None))
    def run():
        (tmp_path/"summary.json").write_text(json.dumps(row),encoding="utf8")
        return audit.audit(tmp_path,56,"vision",None,**flags)
    result = run()
    assert result["pixel_margin_selected"] and not result["ridge_track_enabled"]
    row["early_lift"]["applied"] = True
    with pytest.raises(ValueError, match="early lift during reposition"):
        run()
    row["early_lift"] = lift.skipped()
    row["frame_sha256"]["step0236-front"] = "0"*64
    with pytest.raises(ValueError, match="early lift RGB"):
        run()


def test_old_runner_requires_the_exact_pre_merge_modules(tmp_path, monkeypatch):
    names = ["rollout.py","grasp_dwell.py","side_reposition.py","model.npz"]
    files = [tmp_path/name for name in names]
    files[-1].write_bytes(b"synthetic")
    pin = rollout.digest(files[-1])
    monkeypatch.setattr(rollout,"source_files",lambda *a,**kw:files)
    opts = dict(raise_mm=3,gate_trim=True,recovery=True,refined_handoff=True,model_sha256=pin,
                early_lift=True,ridge_reseat=True,ridge_track=True)
    records = dict(zip(names,[audit.V3_TRACK_RUNNER,audit.OLD_DWELL,audit.OLD_REPOSITION,pin]))
    assert not audit.sources(records,files[-1],**opts)
    for key in ("grasp_dwell.py","side_reposition.py"):
        with pytest.raises(ValueError,match="archived source mismatch"):
            audit.sources({**records,key:"f"*64},files[-1],**opts)
    with pytest.raises(ValueError,match="ridge retry"):
        audit.check_ridge_height(dict(ridge_extra_drop_mm=4.,retry_ridge=True),4.,"trial",pre_retry=True)
    with pytest.raises(ValueError,match="pixel margin"):
        audit._check_pixel_margin(dict(pixel_margin=True),True,"trial",archived=True)
