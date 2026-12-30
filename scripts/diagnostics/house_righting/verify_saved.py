"""Additional saved-evidence checks for the +3 mm vision recovery comparison.

Call after audit.batch. The existing audit remains the authority for outcomes,
controls, image estimates and archive compatibility. Nothing here scores a run.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

from scripts.diagnostics.house_righting import audit, rollout
from scripts.diagnostics.house_righting.audit import require

# The standalone two-gate pilot used a different snapshot schedule.
STANDARD = (0, 174, 204, 236, 270, 440, 662, 1081, 1200)
SLIDE = (0, 174, 204, 236, 252, 292, 322, 344, 370, 400, 440, 662, 1081, 1200)
CAMERAS = ("front", "wrist")


def _same(actual, expected, field, tol=1e-6):
    """Match keys and all entries, distinguishing Boolean flags from integers."""
    if isinstance(expected, dict):
        require(isinstance(actual, dict) and actual.keys() == expected.keys(), field+" keys")
        for key, item in expected.items():
            _same(actual[key], item, field+"."+key, tol)
    elif isinstance(expected, list):
        require(isinstance(actual, list) and len(actual) == len(expected), field+" length")
        for x, y in zip(actual, expected):
            _same(x, y, field, tol)
    elif isinstance(expected, float):
        require(type(actual) in (int, float) and abs(actual-expected) <= tol, field)
    else:
        require(type(actual) is type(expected) and actual == expected, field)


def _rgb(path, digest):
    with Image.open(path) as im:
        require(im.format == "PNG" and im.mode == "RGB" and im.size == (640, 480), path.name)
        rgb = np.asarray(im)
    require(rgb.dtype == np.uint8 and audit.sha(rgb) == digest, "RGB checksum "+path.name)
    return rgb


def _frames(folder, row, scene, trace):
    schedule = SLIDE if "slide_gate" in row else STANDARD
    steps = [i for i in schedule if i <= row["steps"]]
    hashes = row["frame_sha256"]
    expected = {f"step{i:04d}-{name}" for i in steps for name in CAMERAS}
    require(set(hashes) == expected, "snapshot inventory")
    for key, digest in hashes.items():
        _rgb(folder/(key+".png"), digest)
    cams = [(0, row["index"], scene["cameras"]), (440, 440, row["new_cameras"])]
    if "recheck_cameras" in row:
        cams.append((252, 252, row["recheck_cameras"]))
    require(("recheck_cameras" in row) == ("recheck" in row or "estimate" in row.get("reposition", {})),
            "recheck inventory")
    clock = trace["camera_frames"]
    for step, index, cameras in cams:
        for col, name in enumerate(CAMERAS):
            camera = cameras[name]
            digest = camera["rgb_sha256"]
            require(camera["shape"] == [480, 640, 3] and camera["update_period_s"] == 1/30
                    and camera["frame"] == clock[step, col] == 1+step//2, "camera metadata")
            if step in steps:
                require(hashes[f"step{step:04d}-{name}"] == digest, "different observation")
            rgb = _rgb(folder/f"ep{index:03d}_start_{name}.png", digest)
            if step == 440 and name == "front":
                front = rgb
    return front, len(expected)+2*len(cams)


def _prefix(row, q0, camera=None):
    """Recompute nominal diagnostics, separately from measured force/velocity."""
    archived = "slide_gate" in row
    slide = row.get("reposition")
    if not row["input"].get("ok"):
        return  # The main audit checks the detection failure.
    pose = row["input"]
    policy = rollout.side_plan if archived or row.get("recovery") else rollout.raised_push
    try:
        _, plan = policy.path(q0, **{k:pose[k] for k in audit.POSE}, raise_mm=3)
    except ValueError as exc:
        _same(row["plan"], dict(ok=False, violations=["ik_rejected"], error=str(exc)), "IK")
        return
    if archived or slide is not None:
        stage = rollout.side_reposition
        first = row["slide_plan"] if archived else slide["first"]
        _same(row["original_rejection"] if archived else slide["original"], plan, "original", .0002)
        paths, initial = stage.first(q0, pose, plan, camera=camera if row.get("pixel_margin") else None)
        if archived:
            initial.pop("cancel_roof_mm")  # Field introduced after the standalone pilot.
        _same(first, initial, "slide", .0002)
        if not row["plan"]["ok"]:
            return  # audit_reposition.verify checks gate cancellation and second refusal.
        post = row["recheck"] if archived else slide["estimate"]
        _, plan = stage.second(q0, post, initial, paths["exit"][-1], camera=camera)
        if archived:
            plan["connector"].pop("cancel_roof_mm")
    _same(row["plan"], plan, "nominal push", .0002)


def _v4(row, q440, front, model):
    """Original planner diagnostics precede the online brake and opening delay."""
    want = row["planned_followup"] and row["termination"] != "followup_planning_error"
    require(("followup_plan" in row) == want, "v4 diagnostics")
    if not want:
        return
    if row.get("recovery"):
        dwell = rollout.grasp_dwell
        _, _, plan, _ = dwell.plan(model, q440, front, row["new_cameras"]["front"], dwell.reference(row),
                                   refine=row.get("refined_handoff", False),
                                   **({"retry_ridge": True} if row.get("retry_ridge") else {}),
                                   **({"extra_drop_mm": row["ridge_extra_drop_mm"]} if row.get("ridge_extra_drop_mm") else {}))
    else:
        _, plan = rollout.yaw.make_plan(rollout.house_yaw_commands.plan, model, q440, row["pose_input"])
    _same(row["followup_plan"], rollout.yaw.native(plan), "nominal v4", .0002)


def verify(folder, row, trace, model):
    """Verify all scheduled RGB files and episode summaries. Return RGB file count."""
    require(row["kind"] == "vision" and row["raise_mm"] == 3 and "gate_trim" in row,
            "expected +3 mm vision and gate trim")
    require(audit.yaw.replay.digest(folder/"reset.json") == row["reset_sha256"], "changed reset")
    scene = audit.load(folder/"reset.json")
    require(scene["index"] == row["index"], "wrong reset")
    front, count = _frames(folder, row, scene, trace)
    _same(audit.load(folder/"righting.json"), row["righting"], "righting sidecar", 0.)
    for field, expected in (
        ("righting", rollout.righted(trace)),
        ("initial_contacts", rollout.contacts_summary(trace, 440)),
        ("full_contacts", rollout.contacts_summary(trace, row["steps"])),
        ("support", rollout.visual.contact_report(trace["contacts"], trace["warmup_contacts"], row["stacked"])),
    ):
        _same(row[field], rollout.yaw.native(expected), field)
    q = trace["joint_pos"]
    _prefix(row, q[0], scene["cameras"]["front"])
    _v4(row, q[440], front, model)
    return count
