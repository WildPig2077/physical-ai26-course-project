"""Independent checks for the optional, image-triggered two-gate recovery prefix."""
from __future__ import annotations

import hashlib
import numpy as np
from PIL import Image

from scripts.diagnostics.house_righting import controller, push, side_plan, vision
from . import side_reposition as stage


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same(a, b, name, tol=1e-6):
    require(np.shape(a) == np.shape(b) and np.allclose(a, b, atol=tol, rtol=0), name)


def compare(actual, expected, name):
    if isinstance(expected, dict):
        require(isinstance(actual, dict) and actual.keys() == expected.keys(), name)
        for key, value in expected.items():
            compare(actual[key], value, name+"."+key)
    elif isinstance(expected, (str, bool, int, type(None))) or (
            isinstance(expected, list) and (not expected or isinstance(expected[0], str))):
        require(actual == expected, name)
    else:
        same(actual, expected, name)


def _check_frame(folder, row, scene):
    cams = row["recheck_cameras"]
    for key in ("pos_m", "quat_wxyz", "intrinsics"):
        same(cams["front"][key], scene["cameras"]["front"][key], "fixed front camera")
    for name in ("front", "wrist"):
        cam = cams[name]
        with Image.open(folder/f"ep252_start_{name}.png") as im:
            img = np.asarray(im)
        require(cam["frame"] == 127 and cam["update_period_s"] == 1/30
                and img.shape == (480, 640, 3) and img.dtype == np.uint8
                and hashlib.sha256(img.tobytes()).hexdigest() == cam["rgb_sha256"], "raised frame")
        if name == "front":
            front = img
    return front, cams["front"]


def _estimate(rgb, cam):
    return vision.estimate(rgb, cam["pos_m"], cam["quat_wxyz"], cam["intrinsics"])


def _sat(pose, d, offset, half):
    red = np.r_[pose["red_xy"], push.p.TABLE+half[2]] + offset*d
    green = np.r_[pose["green_xy"], push.p.TABLE+.019277]
    a = np.array([[d[1], -d[0], 0.], d, [0., 0., 1.]])
    b = push._axes(pose["green_yaw_deg"])
    axes = np.vstack((a, b))
    extent = abs(axes@a.T)@half + abs(axes@b.T)@np.array([.032129, .019278, .019277])
    return 1e3*np.max(abs(axes@(red-green))-extent)


def sweeps(pose, meta, first, stroke):
    d = np.r_[meta["push_dir_xy"], 0.]
    half = stroke/2 if first else 0.
    if first:
        gap = _sat(pose, d, half, [.035356, .027678+half, .017695])
        same(gap, meta["slide_bridge_mm"], "slide sweep")
        require(gap >= 5. and meta["passive_roof_mm"] >= 5., "unsafe slide")
    gap = _sat(pose, d, .022695+half, [.035356, .040374+half, .02502])
    same(gap, meta["reverse_tumble_bridge_mm" if first else "roof_bridge_mm"], "tumble sweep")
    require(gap >= 5., "unsafe tumble")
    for stats in ([meta] if first else [meta, meta["connector"]]):
        require(stats["prepush_roof_mm"] >= 5. and stats["tool_bridge_mm"] >= 5.
                and stats["tool_table_mm"] >= 24. and np.radians(stats["min_joint_margin_deg"]) > 1e-5
                and np.all(np.array(stats["peak_rad_s"]) <= push.p.LIMIT), "nominal motion")


def _physical(t, force, pose, meta, gate, first):
    start, stop = (0, 252) if first else (253, 440)
    index = slice(start, stop+1)
    after = gate["step"]-start+1
    active = int(meta["active"] == "right")
    roof = force[index, :, 2].copy()
    if gate["passed"]:
        roof[after:, 9+active] = 0.
    require(not roof.any(), "early or non-active roof contact")
    _, hulls = push._hulls(t["joint_pos"][index])
    floor = 1e3*(min(h[:, :, 2].min() for h in hulls)-push.p.TABLE)

    def gap(colour, z, half, end=None):
        center = np.r_[pose[colour+"_xy"], push.p.TABLE+z]
        axes = push._axes(pose[colour+"_yaw_deg"])
        return 1e3*min(push._clearance(h[:end], center, axes, np.array(half)) for h in hulls)

    roof = gap("red", .017695, [.035356, .017678, .017695], after)
    bridge = gap("green", .019277, [.032129, .019278, .019277])
    require(floor >= 24. and min(roof, bridge) >= 5., "measured hand clearance")


def _gate(t, meta, record, begin):
    end = begin+18
    motion = side_plan.geometry(t["joint_pos"][:end+1], meta)
    hits = [i for i in range(begin, end+1) if push.gate(motion[i-3:i+1])]
    require(record["step"] == (hits[0] if hits else end) and record["passed"] == bool(hits),
            "four-sample gate or deadline")


def _rates(t):
    q = t["joint_pos"]
    commanded = np.vstack((q[0, :7], t["commands"][:, :7], t["followup"][:, :7])).astype(float)
    speed = abs(np.diff(commanded, axis=0))*60
    require(np.all(speed <= push.p.LIMIT) and (commanded > push.p.arm._LOW).all()
            and (commanded < push.p.arm._HIGH).all(), "prefix, handoff or v4 rate/limit")
    if len(t["followup"]):
        same(t["followup"][0, :7], q[440, :7], "handoff start", 1e-4)


def verify(folder, t, row, scene, image, force):
    """Call only for a current recovery run, before the ordinary prefix check.

    Return None if the ordinary checker is required. Never trust a trace's
    branch marker alone. The caller still audits the original handoff/outcome.
    """
    data = row.get("reposition")
    detected = _estimate(image, scene["cameras"]["front"])
    if not detected.get("ok"):
        require(data is None, "reposition without a visible side")
        return None
    pose = row["input"]
    compare(pose, detected, "first image")
    q = t["joint_pos"]
    try:
        _, original = side_plan.path(q[0], **{k:pose[k] for k in stage.FIELDS}, raise_mm=3)
    except ValueError:
        require(data is None, "reposition after IK failure")
        return None
    camera = scene["cameras"]["front"] if row.get("pixel_margin") else None
    prepared = stage.prepare(q[0], pose, original, camera=camera)
    require((prepared is not None) == (data is not None), "missing or invented reposition")
    if prepared is None:
        return None
    require(row["kind"] == "vision" and row.get("recovery") is True and row["raise_mm"] == 3,
            "wrong reposition protocol")
    commands = []

    def observe(i):
        return q[i], t["joint_vel"][i], force[i], t["contacts"][i, 3:7]

    def look():
        compare(data["estimate"], _estimate(*_check_frame(folder, row, scene)), "recheck image")
        return data["estimate"]

    ctl = controller.Controller(q[0])
    expected, refs, tips = stage.run(q[0], pose, original, prepared, ctl, observe, commands.append, look, camera=camera)
    for k, v in expected.items():
        compare(row[k], v, k)
    require(("estimate" in data) == ("recheck_cameras" in row), "unexpected recheck")
    same(t["nominal_arm"], refs, "dual references")
    same(t["measured_finger_mm"], tips, "dual fingers", 1e-5)
    same(t["commands"], commands, "dual actions")
    require(ctl.clips == row["rate_limited_steps"], "dual clipping")
    _rates(t)
    sweeps(pose, data["first"], True, stage.SLIDE)
    require(data["first"]["cancel_roof_mm"] >= 5., "first cancellation")
    if row["plan"]["ok"]:
        sweeps(data["estimate"], row["plan"], False, stage.SLIDE)
        require(row["plan"]["connector"]["cancel_roof_mm"] >= 5., "second cancellation")
    if row["alarms"]:
        require(data["status"] == "stopped" and not row["executed_followup"], "motion after alarm")
    else:
        require(not force[:441, :, :2].any() and not force[:441, :, 3:].any()
                and not t["roof_bridge_norm_N"][:441].any()
                and not t["table_patch"][:441, :, :, 0].any(), "prefix collision")
        _gate(t, data["first"], data["gate"], 174)
        _physical(t, force, pose, data["first"], data["gate"], True)
        if row["plan"]["ok"]:
            _gate(t, row["plan"], row["gate"], 322)
            _physical(t, force, data["estimate"], row["plan"], row["gate"], False)
        else:
            require(not force[253:441, :, 2].any(), "contact after second refusal")
    return row["plan"], row["push_started"]
