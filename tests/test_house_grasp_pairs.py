"""Paired grasp evidence. No Isaac Sim, checkpoints or private archives needed."""
import io
import json
import sys

import numpy as np
import pytest

from scripts.analysis import house_grasp_pairs as pairs
from scripts.diagnostics.house_righting import audit, grasp_dwell, rollout, verify_saved


def run(seed, *, candidate=False, ids=(60, 61)):
    records = []
    for i in ids:
        win = int((i == 60) == candidate)
        record = dict(index=i, pilot_seed=seed, family_seed=seed*100+i//2, complete_launch=1,
                      start="a", prefix_command="b", prefix_state="c", front440="d",
                      stacked=win, placed=win, speed_only=0, gap_rejected=1-win,
                      gap_retry_executed=0, extra_drop_applied_mm=0.,
                      **{k:0 if win else None for k in pairs.CONTACTS})
        records.append(record)
    return dict(common={"model.npz":"same", "success.py":"same"}, code={"grasp_dwell.py":str(candidate)},
                trial_sha256="t", indices=list(ids), rows=records)


def test_keep_mismatch_and_distinct_scores_and_missing_contact_windows():
    a, b = run(9323), run(9323, candidate=True)
    b["rows"][0].update(prefix_state="different", front440="other", stacked=0, speed_only=1,
                        preclose_roof_ticks=3, gap_retry_executed=1)
    rows, report = pairs.compare([a], [b], [9323], [60, 61])
    assert report["n"] == len(rows) == 2
    assert report["placed"] == dict(control=1, candidate=1, gained=["9323-60"], lost=["9323-61"])
    assert report["stacked"] == dict(control=1, candidate=0, gained=[], lost=["9323-61"])
    assert report["candidate"]["preclose_roof_ticks"] == dict(observed=1, cases=["9323-60"])
    assert report["candidate"]["gap_retry_executed"]["cases"] == ["9323-60"]
    assert report["prefix_mismatches"]["same_prefix_state"] == ["9323-60"]
    assert rows[0]["same_prefix_command"] == 1 and rows[0]["same_front440"] == 0
    assert rows[0]["control_preclose_roof_ticks"] is None


def test_four_whole_launches_keep_repeated_indices_distinct():
    a = [run(seed, ids=pairs.IDS) for seed in pairs.SEEDS]
    b = [run(seed, ids=pairs.IDS, candidate=True) for seed in pairs.SEEDS]
    rows, report = pairs.compare(a, b, pairs.SEEDS, pairs.IDS)
    assert len({r["case"] for r in rows}) == report["n"] == 96
    assert report["placed"]["gained"] == ["9318-60", "9321-60", "9322-60", "9323-60"]
    b[-1]["code"]["grasp_dwell.py"] = "another build"
    with pytest.raises(ValueError, match="mixed builds"):
        pairs.compare(a, b, pairs.SEEDS, pairs.IDS)


@pytest.mark.parametrize("change", [
    lambda b: b["rows"][0].update(complete_launch=0),
    lambda b: b["rows"][0].update(family_seed=4),
    lambda b: b["rows"][1].update(pilot_seed=9322),
    lambda b: b["rows"].reverse(),
    lambda b: b["indices"].reverse(),
    lambda b: b["rows"].pop(),
    lambda b: b["rows"][0].update(index=61),
    lambda b: b["common"].update({"model.npz":"other"}),
    lambda b: b["common"].update({"success.py":"other"}),
])
def test_incomplete_mispaired_or_uncontrolled_launch_rejected(change):
    a, b = run(9323), run(9323, candidate=True)
    change(b)
    with pytest.raises(ValueError):
        pairs.compare([a], [b], [9323], [60, 61])


def test_no_implicit_subsets_or_double_counting():
    a = run(9323)
    with pytest.raises(ValueError, match="seeds"):
        pairs.compare([a, a], [a, a], [9323, 9323], [60, 61])
    with pytest.raises(ValueError, match="cases"):
        pairs.compare([a], [a], [9323], pairs.IDS)
    with pytest.raises(ValueError, match="indices"):
        pairs.compare([a], [a], [9323], [60, 60])
    with pytest.raises(ValueError, match="launch"):
        pairs.compare([], [a], [9323], [60, 61])


def test_count_bilateral_while_closed_and_mutual_finger_contacts_once_per_tick():
    trace = dict(action=np.ones((448, 8)), pair_N=np.zeros((449, 11, 17, 3)),
                 contacts=np.zeros((449, 7)), red_center_m=np.zeros((449, 3)))
    trace["action"][441:446, 7] = -1  # closed steps 442 through 446 inclusive
    trace["contacts"][441:448, 3:5] = 1.
    trace["contacts"][443:445, 4] = 0.
    trace["red_center_m"][446, 2] = .175
    trace["red_center_m"][447, 2] = .2
    trace["pair_N"][440:442, 9, 16, 2] = 1.
    trace["pair_N"][441, 10, 15, 2] = -1.
    assert pairs.grip(trace, 442) == dict(closed_ticks=5, bilateral_ticks=3, finger_self_ticks=1, lift_mm=175.)
    assert all(v is None for v in pairs.grip({}, None).values())


def test_requested_extra_height_is_not_an_applied_intervention(tmp_path, monkeypatch):
    row = dict(executed_followup=True, input=dict(red_yaw_deg=0),
               new_cameras={"front":{"rgb_sha256":"f"}},
               grasp_guard=dict(ridge_shift_mm=-18., nominal_gap_mm=5.8))
    monkeypatch.setattr(verify_saved, "_rgb", lambda *args: None)
    monkeypatch.setattr(grasp_dwell, "_original",
                        lambda *args: (None, None, {"violations":["approach_bridge_gap"]}, {}))
    trace = {"joint_pos":np.zeros((441, 9))}
    result = pairs.intervention(row, trace, tmp_path, None, 4.)
    assert result["gap_retry_executed"] and result["extra_drop_applied_mm"] == 0.
    row["grasp_guard"].update(ridge_shift_mm=-19.5, ridge_drop_mm=5.5, begin=211,
                              preclose_ticks=4, extra_drop_mm=4.)
    assert pairs.intervention(row, trace, tmp_path, None, 4.)["extra_drop_applied_mm"] == 4.
    with pytest.raises(ValueError, match="lowered grasp"):
        pairs.intervention(row, trace, tmp_path, None, 2.)


def test_audit_receives_full_launch_without_index_filter_and_explicit_pin(tmp_path, monkeypatch):
    weight = tmp_path/"model.npz"
    pin = "f"*64
    source = dict.fromkeys(pairs.CHANGED, "c"*64)
    source["model.npz"] = pin
    trial = dict(indices=[62], ridge_extra_drop_mm=4., source_sha256=source)
    (tmp_path/"trial.json").write_text(json.dumps(trial))
    expected = dict(raise_mm=3, pilot_seed=9323, gate_trim=True, recovery=True,
                    refined_handoff=True, ridge_extra_drop_mm=4., model_sha256=pin)

    def batch(root, kind, path, **options):
        assert (root, kind, path) == (tmp_path, "vision", weight)
        assert options == expected
        return [dict(index=62)]

    monkeypatch.setattr(audit, "batch", batch)
    monkeypatch.setattr(rollout, "source_files", lambda *a, **k: [weight])
    monkeypatch.setattr(audit.yaw.student, "VisualIL", lambda *a, **k: type("Student", (), {"model":{}}))
    monkeypatch.setattr(pairs, "episode", lambda root, r, m, d: r)
    assert pairs.audit_launch(tmp_path, 9323, weight, pin, 4.)["rows"] == [dict(index=62)]


def test_worker_preserves_numpy_scalar_measurements(monkeypatch, capsys):
    args = dict(roots=["input"], seeds=[9323], weight="model.npz", pin=None, drop=0., retry=False)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(args)))
    monkeypatch.setattr(pairs, "audit_launch", lambda *a: {"peak":np.float32(14.25)})
    pairs.worker()
    assert json.loads(capsys.readouterr().out) == [{"peak":14.25}]


def test_only_explicit_margin_comparison_can_change_reposition_source(tmp_path, monkeypatch):
    out = tmp_path/"pairs.csv"
    argv = ["pairs", "--control-code", "a", "--candidate-code", "b", "--control", "a", "--candidate", "b",
            "--model-dir", "v4", "--out", str(out), "--pilot-seed", "9323", "--indices", "60", "61",
            "--control-retry-ridge", "--retry-ridge"]
    seen = []

    def audited(code, roots, seeds, weight, pin, drop, retry, pixel_margin=False, tracked=False):
        assert not tracked
        seen.append((retry, pixel_margin))
        arm = run(9323, candidate=pixel_margin)
        arm["common"]["side_reposition.py"] = str(code)
        if pixel_margin:
            for row in arm["rows"]:
                row["pixel_margin_selected"] = int(row["index"] == 61)
        return [arm]

    monkeypatch.setattr(pairs, "audited", audited)
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError, match="shared sources"):
        pairs.main()
    monkeypatch.setattr(sys, "argv", argv+["--pixel-margin"])
    pairs.main()
    summary = json.loads((tmp_path/"pairs-summary.json").read_text())
    assert seen[-2:] == [(True, False), (True, True)]
    assert summary["control_retry_ridge"] and summary["candidate_retry_ridge"] and summary["candidate_pixel_margin"]
    assert summary["candidate"]["pixel_margin_selected"] == ["9323-61"]
    assert summary["control_code"]["side_reposition.py"] == "a"
    assert summary["candidate_code"]["side_reposition.py"] == "b"


@pytest.mark.parametrize("error", ["", "missing", "shared"])
def test_explicit_tracked_push_keeps_module_pins_and_shared_checks(tmp_path, monkeypatch, error):
    out = tmp_path/"tracked.csv"
    monkeypatch.setattr(sys, "argv", ["pairs", "--control-code", "a", "--candidate-code", "b",
                        "--control", "old", "--candidate", "new", "--model-dir", "v4",
                        "--out", str(out), "--pilot-seed", "9323", "--indices", "60", "61", "--tracked-push"])

    def audited(code, *args, tracked=False):
        assert tracked == (str(code) == "b")
        arm = run(9323, candidate=tracked)
        if tracked:
            arm["common"].update(dict.fromkeys(pairs.TRACK_SOURCES, "digest"))
            if error == "missing":
                del arm["common"]["ridge_track.py"]
            if error == "shared":
                arm["common"]["success.py"] = "different"
            for row in arm["rows"]:
                row.update(dict.fromkeys(pairs.TRACK_ACTIONS, int(row["index"] == 61)))
        return [arm]

    monkeypatch.setattr(pairs, "audited", audited)
    if error:
        with pytest.raises(ValueError, match="missing push source|different scene"):
            pairs.main()
        assert not out.exists()
        return
    pairs.main()
    report = json.loads((tmp_path/"tracked-summary.json").read_text())
    for key in pairs.TRACK_SOURCES:
        assert report["candidate_code"][key] == "digest"
    for key in pairs.TRACK_ACTIONS:
        assert report["candidate"][key] == ["9323-61"]


def test_cli_writes_no_input_paths_and_refuses_overwrite(tmp_path, monkeypatch):
    out = tmp_path/"pairs.csv"
    monkeypatch.setattr(sys, "argv", ["pairs", "--control-code", "private-a", "--candidate-code", "private-b",
                        "--control", "private-baseline", "--candidate", "private-trial", "--model-dir", "private-v4",
                        "--out", str(out), "--pilot-seed", "9323", "--indices", "60", "61"])
    runs = iter(([run(9323)], [run(9323, candidate=True)]))
    monkeypatch.setattr(pairs, "audited", lambda *a, **kw: next(runs))
    pairs.main()
    summary = (tmp_path/"pairs-summary.json").read_text()
    assert json.loads(summary)["n"] == 2
    assert "private" not in summary+out.read_text()
    with pytest.raises(ValueError, match="fresh"):
        pairs.main()
    monkeypatch.setattr(sys, "argv", sys.argv+["--model-sha256", ""])
    with pytest.raises(ValueError, match="pin"):
        pairs.main()
