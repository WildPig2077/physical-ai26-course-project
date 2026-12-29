"""Seed routing and batch-level guards. No simulator, checkpoint or retained set."""
import json
from pathlib import Path

import pytest

from scripts.diagnostics import house_yaw_seed_audit as extra
from scripts.diagnostics import house_xy_yaw_audit as original
from scripts.diagnostics import house_xy_yaw_rollout as run


def test_seed_defaults_and_design_are_independent():
    assert run.pilot_indices(9317) == list(range(48))
    ids = list(range(3, 48, 4))
    seen = {original.CASES[i][0]["family_seed"] for i in ids}
    for seed in (9318, 9319, 9320):
        assert run.pilot_indices(seed) == ids
        assert run.pilot_indices(seed, [3, 47]) == [3, 47]
        cases = list(run.reset.cases(seed))
        assert all(cases[i][1] == "D" and cases[i][4] == 0 for i in ids)
        fresh = {cases[i][0]["family_seed"] for i in ids}
        assert len(fresh) == 12 and fresh.isdisjoint(seen)
        seen.update(fresh)
    assert len(seen) == 48 and run.SEED == 9317
    assert original.CASES == list(run.reset.cases(9317))[:48]
    for seed, subset in ((9316, None), (9318, [0]), (9319, [3, 3]), (9320, [51]), (9317, [])):
        with pytest.raises(ValueError):
            run.pilot_indices(seed, subset)


def header(seed, mode, *, legacy=True):
    # Read only public program files. No action or observation fixture is required.
    modules = [run.reset, run.reset.pilot, run.reset.replay, run.replay, run.paired,
               run.visual, run.vision, run.evidence, run.student]
    if not legacy:
        modules += [run, run.ik, run.contour, run.evidence.t039]
    paths = [Path(m.__file__) for m in modules] + [Path(original.inspect.getfile(original.plan))]
    paths += [original.SIM/n for n in ("startup.py", "success.py", "house_assembly_env_cfg.py")]
    manifest = {p.name:run.replay.digest(p) for p in paths}
    data = dict(mode=mode, seed=seed, complete=True, rankable=False, source_sha256=manifest,
                indices=list(extra.INDICES), episodes=[dict(episode=i, variant="D") for i in extra.INDICES])
    if legacy:
        manifest["run_yaw.py"] = extra.LAUNCHERS[seed][int(mode == "contour")]
        if mode == "contour":
            manifest["visible.py"] = run.replay.digest(Path(run.contour.__file__))
            data.update(mode="rgb", estimator="visible")
    else:
        data["device_name"] = "Test GPU"
    return data


@pytest.mark.parametrize("mode", ["gt", "rgb", "contour"])
def test_extra_launcher_is_seed_specific_and_cannot_enter_original_study(mode):
    data = header(9318, mode)
    _, device = extra.check_header(data, 9318, mode)
    assert device == ""
    with pytest.raises(ValueError, match="launcher"):
        original.sources(data["source_sha256"], mode)
    data["seed"] = 9319
    with pytest.raises(ValueError, match="launcher"):
        extra.check_header(data, 9319, mode)
    data["source_sha256"]["run_yaw.py"] = None
    with pytest.raises(ValueError, match="launcher"):
        extra.check_header(data, 9319, mode)


def test_complete_d_order_and_public_device_are_required():
    data = header(9320, "contour", legacy=False)
    assert extra.check_header(data, 9320, "contour")[1] == "Test GPU"
    with pytest.raises(ValueError, match="device"):
        extra.check_header(dict(data, device_name=None), 9320, "contour")
    with pytest.raises(ValueError, match="D batch"):
        extra.check_header(dict(data, indices=data["indices"][::-1]), 9320, "contour")
    with pytest.raises(ValueError, match="D batch"):
        extra.check_header(dict(data, complete=False), 9320, "contour")
    data["episodes"][0]["variant"] = "A"
    with pytest.raises(ValueError, match="variant"):
        extra.check_header(data, 9320, "contour")


def test_pairing_uses_seed_and_index_and_keeps_image_differences(tmp_path, monkeypatch):
    def synthetic(mode, folder, model, data, partial, seed, cases, expected_indices):
        assert not partial and cases == list(run.reset.cases(seed))[:48]
        return {i: (dict(index=i, mode=mode, success=int(mode != "rgb")),
                    (seed, i, 1, mode, "same wrist")) for i in expected_indices}

    monkeypatch.setattr(original, "_read_run", synthetic)
    for group, seed in extra.GROUPS:
        for mode, suffix in extra.MODES:
            folder = tmp_path/f"{group}d{suffix}"
            folder.mkdir()
            (folder/"summary.json").write_text(json.dumps(header(seed, mode, legacy=False)), encoding="utf8")
    rows = extra.verify_study(tmp_path, None)
    assert len(rows) == 108 and len({r["design_id"] for r in rows}) == 36
    assert sum(r["success"] for r in rows) == 72
    assert all(r["paired_design"] and r["device_verified"] for r in rows)
    assert all(r["identical_physics"] and r["identical_wrist"] and not r["identical_front"] for r in rows)
    file = tmp_path/"bdrgb"/"summary.json"
    data = json.loads(file.read_bytes())
    data["device_name"] = "Other GPU"
    file.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError, match="device"):
        extra.verify_study(tmp_path, None)
