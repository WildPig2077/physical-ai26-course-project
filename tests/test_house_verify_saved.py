"""Saved RGB and numeric evidence. CPU-only, with no private inputs or file output."""
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from scripts.diagnostics.house_righting import verify_saved as saved


def test_pixel_digest_instead_of_encoded_png(monkeypatch):
    rgb = np.zeros((480, 640, 3), dtype=np.uint8)
    rgb[1, 2] = [4, 5, 6]
    digest = saved.audit.sha(rgb)
    path = Path("step0174-front.png")
    op = Image.open

    def read(_):
        stream = BytesIO()
        Image.fromarray(rgb).save(stream, format="PNG")
        stream.seek(0)
        return op(stream)

    monkeypatch.setattr(saved.Image, "open", read)
    assert np.array_equal(saved._rgb(path, digest), rgb)
    rgb[1, 2, 1] += 1
    with pytest.raises(ValueError, match="RGB checksum"):
        saved._rgb(path, digest)


def snapshots(steps=440, *, two=False, archive=False):
    clock = np.repeat((1+np.arange(steps+1)//2)[:, None], 2, axis=1)
    schedule = saved.SLIDE if archive else saved.STANDARD
    hashes = {f"step{s:04d}-{cam}": f"{cam}-{s}" for s in schedule if s <= steps for cam in saved.CAMERAS}

    def meta(s):
        return {cam: dict(frame=1+s//2, shape=[480, 640, 3], update_period_s=1/30,
                          rgb_sha256=f"{cam}-{s}") for cam in saved.CAMERAS}

    row = dict(index=66, steps=steps, frame_sha256=hashes, new_cameras=meta(440))
    if archive:
        row.update(slide_gate={}, recheck={}, recheck_cameras=meta(252))
    elif two:
        row.update(reposition={"estimate": {}}, recheck_cameras=meta(252))
    return row, dict(cameras=meta(0)), dict(camera_frames=clock)


@pytest.mark.parametrize("steps,two,archive,files", [
    (440, False, False, 16), (1178, False, False, 20), (1200, False, False, 22),
    (1178, True, False, 22), (1178, True, True, 32),
])
def test_each_schedule_and_saved_copies(monkeypatch, steps, two, archive, files):
    row, scene, trace = snapshots(steps, two=two, archive=archive)
    opened = {}
    monkeypatch.setattr(saved, "_rgb", lambda path, digest: opened.setdefault(path.name, digest))
    front, count = saved._frames(Path("."), row, scene, trace)
    assert count == len(opened) == files and front == "front-440"
    assert opened["ep066_start_front.png"] == "front-0"
    assert opened["ep440_start_wrist.png"] == "wrist-440"
    if two:
        assert opened["ep252_start_front.png"] == "front-252"
        assert ("step0252-front.png" in opened) == archive


@pytest.mark.parametrize("error", ["hash", "removed", "extra", "clock", "copy", "recheck"])
def test_omissions_and_mismatches(monkeypatch, error):
    row, scene, trace = snapshots(1200, two=True, archive=True)
    hashes = row["frame_sha256"]
    if error == "hash":
        hashes["step0174-front"] = "invalid"
    if error == "removed":
        hashes.pop("step0662-wrist")
    if error == "extra":
        hashes["step1000-front"] = "front-1000"
    if error == "clock":
        trace["camera_frames"][252, 1] = 126
    if error == "copy":
        row["new_cameras"]["wrist"]["rgb_sha256"] = "wrong"
    if error == "recheck":
        del row["recheck_cameras"]

    def read(path, digest):
        if digest == "invalid":
            raise ValueError(path.name)

    monkeypatch.setattr(saved, "_rgb", read)
    with pytest.raises(ValueError):
        saved._frames(Path("."), row, scene, trace)


@pytest.mark.parametrize("changed", [
    {"peak_red_speed_mm_s": 1e6}, {"valid_steps": True}, {"passed": 1},
    {"limits": [88.]*7}, {"new": 0.}, {"violations": ["unexpected"]},
])
def test_unchanged_score_does_not_mask_corrupt_diagnostics(changed):
    source = dict(peak_red_speed_mm_s=.2, valid_steps=1, passed=True, limits=[1.]*7, violations=[])
    saved._same({**source, "peak_red_speed_mm_s": .2000001}, source, "diagnostic")
    with pytest.raises(ValueError):
        saved._same({**source, **changed}, source, "diagnostic")


def test_v4_nominal_peak_is_rebuilt_before_online_guards(monkeypatch):
    plan = dict(ok=True, violations=[], peak_rad_s=[1.]*7)
    row = dict(planned_followup=True, termination="stack_timeout",
               pose_input={}, followup_plan=plan.copy())
    monkeypatch.setattr(saved.rollout.yaw, "make_plan", lambda *args: (None, plan))
    saved._v4(row, None, None, None)
    row["followup_plan"]["peak_rad_s"] = [88.]*7
    with pytest.raises(ValueError, match="peak_rad_s"):
        saved._v4(row, None, None, None)
    row.update(planned_followup=False, termination="no_visual_handoff")
    with pytest.raises(ValueError, match="v4 diagnostics"):
        saved._v4(row, None, None, None)
