"""Front-contour margin for an accepted tilted push. No simulator or case IDs."""
from copy import deepcopy

import numpy as np
import pytest

from scripts.diagnostics.house_righting import audit, audit_reposition, rollout, side_plan, verify_saved
from scripts.diagnostics.house_righting import side_reposition as stage


@pytest.fixture(scope="module")
def tilted():
    q = np.r_[0., np.deg2rad(-34), 0., -3*np.pi/4, 0., np.pi/2, np.pi/4, .04, .04]
    camera = dict(pos_m=[3.3, 2.55, 1.1], quat_wxyz=[.697725, .114805, .114805, -.697725],
                  intrinsics=[[924., 0., 320.], [0., 924., 240.], [0., 0., 1.]])
    pose = dict(red_xy=[3.383, .902], red_yaw_deg=122., roll_deg=-90.,
                green_xy=[3.482, .906], green_yaw_deg=108., ok=True, reason="side",
                red_edge_error_px=.25, green={"edge_error_px": .25})
    _, plan = side_plan.path(q, **{k: pose[k] for k in stage.FIELDS})
    assert plan["ok"] and not plan["violations"] and plan["tilt_deg"] > 0
    return q, pose, plan, camera


def test_option_is_explicit_on_both_sides(tmp_path):
    for parser, request in ((rollout.build_parser(), ["--out-dir", "run"]),
                            (audit.build_parser(), ["run", "--out", "out.csv"])):
        args = [*request, "--kind", "vision", "--model-dir", "v4"]
        assert not parser.parse_args(args).pixel_margin
        selected = parser.parse_args([*args, "--pixel-margin", "--retry-ridge", "--ridge-extra-drop-mm", "4"])
        assert selected.pixel_margin and selected.retry_ridge and selected.ridge_extra_drop_mm == 4.
    with pytest.raises(ValueError, match="requires recovery"):
        audit.batch(tmp_path, "vision", None, pixel_margin=True)


@pytest.mark.parametrize("record,requested", [({}, True), ({}, False), ({"pixel_margin": True}, False),
                                              ({"pixel_margin": 1}, True), ({"pixel_margin": 0}, False)])
def test_an_archive_cannot_switch_the_experiment(record, requested):
    with pytest.raises(ValueError, match="trial pixel margin"):
        audit._check_pixel_margin(record, requested, "trial")
    audit._check_pixel_margin({}, False, "trial", archived=True)
    with pytest.raises(ValueError, match="trial pixel margin"):
        audit._check_pixel_margin({"pixel_margin": False}, False, "trial", archived=True)


def test_both_contours_use_the_least_resolved_direction(tilted, monkeypatch):
    q, pose, plan, camera = tilted
    # 500 px/m in the least resolved direction. (0.25 + 0.5) px costs 1.5 mm.
    projection = np.array([[1000., 0., 0., 0.], [0., 500., 0., 0.], [0., 0., 0., 1.]])
    monkeypatch.setattr(stage, "projection", lambda *_: projection)
    pose = dict(pose, green={"edge_error_px": .5})
    plan = dict(plan, roof_bridge_mm=6.5)
    assert stage.pixel_margin(pose, plan, camera) == dict(
        version=2, rho_mm=1.5, remaining_margin_mm=5., below_pad=False)
    assert stage.prepare(q, pose, plan, camera=camera) is None
    assert stage.pixel_margin(pose, dict(plan, roof_bridge_mm=6.499), camera)["below_pad"]
    projection[1, 1] = 0.
    assert stage.prepare(q, pose, plan, camera=camera) is None


@pytest.mark.parametrize("updates", [
    {"ok": False}, {"violations": ["joint_limit"]}, {"tilt_deg": 0.},
    {"original_violations": []}, {"roof_bridge_mm": 4.999}, {"roof_bridge_mm": np.nan},
])
def test_only_an_accepted_tilt_can_request_a_precautionary_slide(tilted, updates):
    q, pose, plan, camera = tilted
    assert stage.prepare(q, pose, dict(plan, **updates), camera=camera) is None


@pytest.mark.parametrize("error", [-1., 1.501, np.inf, np.nan])
def test_bad_contours_do_not_create_a_slide(tilted, error):
    q, pose, plan, camera = tilted
    assert stage.prepare(q, dict(pose, red_edge_error_px=error), plan, camera=camera) is None


def test_initial_guard_and_second_view_are_both_required(tilted, monkeypatch):
    q, pose, plan, camera = tilted
    original = deepcopy(plan)
    assert stage.prepare(q, pose, plan) is None
    refs, first = stage.prepare(q, pose, plan, camera=camera)
    audit_reposition.sweeps(pose, first, True, stage.SLIDE)
    assert first["pixel_margin"]["below_pad"] and first["cancel_roof_mm"] >= 5.
    assert first["pixel_margin"]["rho_mm"] == pytest.approx(2.42209, abs=1e-5)
    hover = refs["exit"][-1]
    with pytest.raises(ValueError, match="displacement"):
        stage.second(q, pose, first, hover)
    updated = dict(pose, red_xy=np.array(pose["red_xy"])+.046*np.array(first["push_dir_xy"]))
    _, second = stage.second(q, updated, first, hover, camera=camera)
    audit_reposition.sweeps(updated, second, False, stage.SLIDE)

    def fail(*args):
        raise ValueError("unsafe slide")

    monkeypatch.setattr(stage, "_first_safety", fail)
    assert stage.prepare(q, pose, plan, camera=camera) is None
    assert plan == original


def test_audit_rebuilds_dispatch_and_saved_margin(tilted, monkeypatch):
    q, pose, plan, camera = tilted
    row = dict(input=pose, pixel_margin=True, recovery=True, plan={"ok": False})
    monkeypatch.setattr(audit_reposition, "_estimate", lambda *_: pose)
    with pytest.raises(ValueError, match="missing or invented reposition"):
        audit_reposition.verify(None, {"joint_pos": [q]}, row, {"cameras": {"front": camera}}, None, None)
    _, first = stage.prepare(q, pose, plan, camera=camera)
    row["reposition"] = rollout.yaw.native(dict(original=plan, first=first))
    verify_saved._prefix(row, q, camera)
    row["reposition"]["first"]["pixel_margin"]["rho_mm"] += .1
    with pytest.raises(ValueError, match="rho_mm"):
        verify_saved._prefix(row, q, camera)


def second_view(tilted, along, across):
    q, pose, plan, camera = tilted
    refs, first = stage.prepare(q, pose, plan, camera=camera)
    d = np.array(first["push_dir_xy"])
    xy = np.array(pose["red_xy"])+along*d+across*np.array([d[1], -d[0]])
    return first, refs["exit"][-1], dict(pose, red_xy=xy, red_yaw_deg=121.5)


@pytest.mark.parametrize("along,across,tilt", [(.048, .002, 2.), (.048, .004, 1.), (.050, .004, 0.)])
def test_recheck_spare_finger_and_keep_original_raise(tilted, along, across, tilt):
    q, pose, original, camera = tilted
    first, hover, post = second_view(tilted, along, across)
    refs, plan = stage.second(q, post, first, hover, camera=camera)
    audit_reposition.sweeps(post, plan, False, stage.SLIDE)
    margin = plan["second_margin"]
    assert plan.get("tilt_deg", 0.) == tilt
    assert margin["rho_mm"] != first["pixel_margin"]["rho_mm"]
    assert margin["remaining_margin_mm"] >= 5.
    assert plan["connector"]["tool_bridge_mm"] - margin["rho_mm"] >= 5.
    assert plan["push_raise_mm"] == 3.
    if tilt:
        assert margin["original_tool_bridge_mm"] - margin["rho_mm"] < 5.
        assert plan["original_violations"] == []
    else:
        ordinary = {k: v for k, v in first.items() if k != "pixel_margin"}
        unchanged, _ = stage.second(q, post, ordinary, hover)
        for key in refs:
            np.testing.assert_array_equal(refs[key], unchanged[key])
    record = dict(original=original, first=first, estimate=post)
    row = rollout.yaw.native(dict(input=pose, pixel_margin=True, recovery=True, plan=plan, reposition=record))
    verify_saved._prefix(row, q, camera)
    row["plan"]["second_margin"]["remaining_margin_mm"] += .1
    with pytest.raises(ValueError, match="remaining_margin_mm"):
        verify_saved._prefix(row, q, camera)


def test_second_push_stops_when_no_checked_tilt_is_available(tilted, monkeypatch):
    q, _, _, camera = tilted
    first, hover, post = second_view(tilted, .048, .002)
    with pytest.raises(ValueError, match="calibration"):
        stage.second(q, post, first, hover)
    attempted = []

    def reject(q0, flat, base, red, green, yaw, angle):
        attempted.append(angle)
        # The tilt solver adds 3 mm itself. Its input must still be unraised.
        at_end = np.r_[flat["push"][-1], stage.p.OPEN, stage.p.OPEN]
        assert side_plan.geometry(at_end, base)[0, 0] == pytest.approx(29., abs=.01)
        raise ValueError("IK guard")

    monkeypatch.setattr(side_plan, "_candidate", reject)
    with pytest.raises(ValueError, match="spare finger clearance"):
        stage.second(q, post, first, hover, camera=camera)
    assert attempted == list(range(1, int(stage.PRE_TILT_DEG)+1))


@pytest.mark.parametrize("along,across,tilt", [(.050, .004, 2.), (.048, .002, 12.)])
def test_second_view_after_rejected_roof_sweep(tilted, along, across, tilt):
    q, pose, _, camera = tilted
    pose = dict(pose, green_xy=[3.479, .906])
    _, rejected = side_plan.path(q, **{k: pose[k] for k in stage.FIELDS}, raise_mm=3)
    assert stage.eligible(pose, rejected)
    paths, slide = stage.prepare(q, pose, rejected, camera=camera)
    plain_paths, plain = stage.prepare(q, pose, rejected)
    assert "pixel_margin" not in slide  # The original rejection initiated the slide.
    for key in paths:
        np.testing.assert_array_equal(paths[key], plain_paths[key])
    d = np.array(slide["push_dir_xy"])
    xy = np.array(pose["red_xy"])+along*d+across*np.array([d[1], -d[0]])
    post = dict(pose, red_xy=xy, red_yaw_deg=121.5)
    hover = paths["exit"][-1]
    old, baseline = stage.second(q, post, plain, hover)
    refs, plan = stage.second(q, post, slide, hover, camera=camera)
    assert "second_margin" not in baseline
    assert plan["tilt_deg"] == tilt
    margin = plan["second_margin"]
    assert margin["remaining_margin_mm"] >= 5.
    assert plan["connector"]["tool_bridge_mm"]-margin["rho_mm"] >= 5.
    if tilt == 12.:
        for key in refs:
            np.testing.assert_array_equal(refs[key], old[key])
    else:
        assert "tilt_deg" not in baseline
        assert baseline["tool_bridge_mm"]-margin["rho_mm"] < 5.
    with pytest.raises(ValueError, match="calibration"):
        stage.second(q, post, slide, hover)
    for enabled, first, chosen in ((False, plain, baseline), (True, slide, plan)):
        record = dict(original=rejected, first=first, estimate=post)
        row = rollout.yaw.native(dict(input=pose, pixel_margin=enabled, recovery=True, plan=chosen, reposition=record))
        verify_saved._prefix(row, q, camera)
